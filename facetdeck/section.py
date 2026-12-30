"""Mesh shading and section passes for the viewport's current OpenGL context."""

VERTEX = """
#version 330 core
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
uniform mat4 mvp;
uniform mat4 rotation;
layout(location=2) in vec3 faceColor;
layout(location=3) in float issue;
flat out float flag;
flat out vec3 part;
uniform ivec4 selection;
flat out int selected;
out vec3 up;
out vec3 n;
out vec3 world;
flat out float slope;
uniform bool bed;
uniform bool cap;
uniform float floorZ;
uniform float sectionZ;
void main(){
    flag=issue;
    part=faceColor;
    int face=gl_VertexID/3;
    selected=(face>=selection.x && face<selection.y) ? 1 :
             (face>=selection.z && face<selection.w) ? 2 : 0;
    up=rotation[2].xyz;
    slope=normal.z;
    world=position;
    if(bed || cap){
        vec2 corners[6]=vec2[](vec2(-1,-1),vec2(1,-1),vec2(1,1),vec2(-1,-1),vec2(1,1),vec2(-1,1));
        world=cap ? vec3(corners[gl_VertexID],sectionZ)
                  : vec3(corners[gl_VertexID]*2.6,floorZ-.00005);
    }
    gl_ClipDistance[0]=sectionZ-world.z;
    gl_Position=mvp*vec4(world,1);
    n=mat3(rotation)*normal;
}
"""
FRAGMENT = """
#version 330 core
in vec3 n;
out vec4 color;
uniform bool wire;
uniform bool heat;
uniform bool bed;
uniform bool cap;
uniform float floorZ;
in vec3 world;
flat in float slope;
float grid(vec2 p){
    vec2 delta=abs(fract(p-.5)-.5)/max(fwidth(p),vec2(.0001));
    return 1.-min(min(delta.x,delta.y),1.);
}
uniform float gloss;
uniform float transparency;
uniform bool metallic;
uniform bool silk;
uniform bool carbon;
uniform float cutoff;
uniform float layers;
uniform vec3 tint;
uniform bool useParts;
flat in vec3 part;
flat in int selected;
flat in float flag;
uniform bool inspecting;
in vec3 up;

// Cross-fade power-of-two groups below three pixels per layer. At close
// range the period is exactly one layer and the physical boundaries align.
float grooves(float h){
    float width=max(fwidth(h),.00001);
    float level=max(0.,log2(width*3.));
    float group=exp2(floor(level));
    vec2 p=h/vec2(group,2.*group);
    vec2 distanceToLine=abs(fract(p+.5)-.5);
    vec2 pixelWidth=width/vec2(group,2.*group);
    vec2 lines=1.-smoothstep(vec2(0.),max(pixelWidth,vec2(.1)),distanceToLine);
    return mix(lines.x,lines.y,smoothstep(0.,1.,fract(level)));
}
void main(){
    vec3 bg=vec3(.082,.086,.102);
    if(bed){
        float falloff=1.-smoothstep(.42,1.56,length(world.xy));
        float lines=grid(world.xy*10.)*.065+grid(world.xy*2.)*.05;
        float shadow=exp(-dot(world.xy,world.xy)*6.);
        color=vec4(bg+vec3(falloff*(.023+lines-.056*shadow)),1.);
        return;
    }
    if(cap){
        color=vec4(1.,.61,.22,1.);
        return;
    }
    if(wire && !inspecting){
        color=vec4(.49,.90,.86,1.);
        return;
    }
    vec3 N=normalize(n);
    if(inspecting){
        vec3 mark=flag>0.5?vec3(1.,.18,.21):vec3(.47,.52,.61);
        color=vec4(mark*(.64+.36*abs(N.z)),1.);
        return;
    }
    vec3 pigment=useParts?part:tint;
    if(selected==1) pigment=vec3(1.,.55,.23);
    if(selected==2) pigment=vec3(.22,.72,1.);
    float attenuation=1.;
    if(layers>0.){
        float height=(world.z-floorZ)*layers;
        float side=clamp(1.-slope*slope,0.,1.);
        float visibility=(1.-smoothstep(.18,.50,fwidth(height)))*side;
        vec3 lift=up-N*dot(N,up);
        N=normalize(N-.23*sin(6.2831853*fract(height))*visibility*lift);
        // Flat roofs have constant height. Show parallel extrusion paths there.
        float tracks=(world.x+world.y)*.35355339*layers;
        float line=mix(grooves(tracks),grooves(height),side);
        pigment=mix(pigment,vec3(.23,.82,.86),.34);
        attenuation=1.-.40*line;
    }
    if(N.z<0.) N=-N;
    vec3 L=normalize(vec3(-.55,.76,.62));
    vec3 H=normalize(L+vec3(0,0,1));
    float diffuse=max(dot(N,L),0.);
    float edge=pow(max(1.-N.z,0.),3.);
    float spec=pow(max(dot(N,H),0.),mix(9.,95.,gloss));
    if(silk){
        // Extrusion direction follows the perimeter of a horizontal slice.
        vec3 tangent=cross(up,N);
        if(dot(tangent,tangent)>.0001){
            float along=dot(normalize(tangent),H);
            spec=.6*exp(-48.*along*along)*(.22+.78*diffuse)+.4*spec;
        }
    }
    if(carbon){
        pigment*=.82;
        spec*=.25;
    }
    vec3 base=pigment*(.39+.56*diffuse+.12*N.y);
    vec3 highlight=vec3(.025+.39*gloss)*spec+vec3(.08+.17*gloss)*edge;
    if(metallic){
        vec3 reflection=reflect(vec3(0,0,-1),N);
        float sky=smoothstep(-.17,.23,reflection.y);
        float strip=exp(-70.*pow(abs(reflection.x+.36),2.));
        base=pigment*(.25+.41*sky+.29*diffuse+.46*strip*gloss);
        highlight*=pigment*1.7;
    }
    if(heat && slope<cutoff && world.z>floorZ+.000001){
        color=vec4(vec3(1.,.34,.10)*(.62+.38*diffuse),1.);
        return;
    }
    float alpha=mix(1.,min(1.,.29+.6*edge+spec*.5),transparency);
    color=vec4((base+highlight)*attenuation,alpha);
}"""


def draw_section(g, program, vertex_count):
    """Fill the nonzero winding of the retained mesh, before drawing its surfaces.

    The bed leaves depth clear. Opposite faces of an intact shell cancel in
    stencil, including inside a through bore. The plane writes depth only where
    clipping has opened a shell, so nearer surfaces still occlude it normally.
    """
    g.glClear(g.GL_STENCIL_BUFFER_BIT)
    g.glEnable(g.GL_STENCIL_TEST)
    g.glStencilFunc(g.GL_ALWAYS, 0, 0xFF)
    g.glStencilOpSeparate(g.GL_FRONT, g.GL_KEEP, g.GL_KEEP, g.GL_INCR_WRAP)
    g.glStencilOpSeparate(g.GL_BACK, g.GL_KEEP, g.GL_KEEP, g.GL_DECR_WRAP)
    g.glColorMask(False, False, False, False)
    g.glDepthMask(False)
    g.glDrawArrays(g.GL_TRIANGLES, 0, vertex_count)
    g.glDepthMask(True)
    g.glColorMask(True, True, True, True)
    g.glStencilFunc(g.GL_NOTEQUAL, 0, 0xFF)
    g.glStencilOp(g.GL_KEEP, g.GL_KEEP, g.GL_KEEP)
    cap = g.glGetUniformLocation(program, "cap")
    g.glUniform1i(cap, 1)
    g.glDrawArrays(g.GL_TRIANGLES, 0, 6)
    g.glUniform1i(cap, 0)
    g.glDisable(g.GL_STENCIL_TEST)
