from math import radians, sin

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QMatrix4x4, QQuaternion, QVector3D
from PySide6.QtOpenGLWidgets import QOpenGLWidget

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
out vec3 up;
out vec3 n;
out vec3 world;
flat out float slope;
uniform bool bed;
uniform float floorZ;
void main(){
    flag=issue;
    part=faceColor;
    up=rotation[2].xyz;
    slope=normal.z;
    world=position;
    if(bed){
        vec2 corners[6]=vec2[](vec2(-1,-1),vec2(1,-1),vec2(1,1),vec2(-1,-1),vec2(1,1),vec2(-1,1));
        world=vec3(corners[gl_VertexID]*2.6,floorZ-.00005);
    }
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
uniform float sectionZ;
uniform float layers;
uniform vec3 tint;
uniform bool useParts;
flat in vec3 part;
flat in float flag;
uniform bool inspecting;
in vec3 up;

void main(){
    vec3 bg=vec3(.082,.086,.102);
    if(bed){
        float falloff=1.-smoothstep(.42,1.56,length(world.xy));
        float lines=grid(world.xy*10.)*.065+grid(world.xy*2.)*.05;
        float shadow=exp(-dot(world.xy,world.xy)*6.);
        color=vec4(bg+vec3(falloff*(.023+lines-.056*shadow)),1.);
        return;
    }
    if(world.z>sectionZ) discard;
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
    // Layer count is defined in model space; fade grooves before they alias.
    float height=(world.z-floorZ)*layers;
    float visibility=(1.-smoothstep(.18,.50,fwidth(height)))*(1.-slope*slope);
    if(layers>0. && visibility>0.){
        float phase=6.2831853*fract(height);
        vec3 lift=up-N*dot(N,up);
        N=normalize(N-.23*sin(phase)*visibility*lift);
        pigment*=1.-.125*visibility*pow(.5+.5*cos(phase),5.);
    }
    if(N.z<0.) N=-N;
    vec3 L=normalize(vec3(-.55,.76,.62));
    vec3 H=normalize(L+vec3(0,0,1));
    float diffuse=max(dot(N,L),0.);
    float edge=pow(1.-N.z,3.);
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
    color=vec4(base+highlight,alpha);
}"""


class View(QOpenGLWidget):
    measuringChanged = Signal(bool)

    def __init__(self):
        super().__init__()
        self.data = None
        self.pending = False
        self.wire = False
        self.heat = False
        self.issues = None
        self.uploaded_issues = None
        self.floor = -0.5
        self.angle = 45
        self.section = 1.0
        self.tint = (0.82, 0.83, 0.86)
        self.gloss = 0.35
        self.filament = "PLA"
        self.face_colors = None
        self.layer_height = 0.2
        self.model_span = 1.0
        self.measuring = False
        self.points = []
        self.press = None
        self.home()

    def initializeGL(self):
        import sys

        if sys.platform == "win32":
            import ctypes

            from OpenGL import platform

            # Qt may select its bundled Mesa renderer on a machine without a GPU.
            # Resolve PyOpenGL functions against the driver owning this context.
            if not platform.GetCurrentContext():
                import PySide6
                from OpenGL.platform.win32 import Win32Platform

                qt = PySide6.__path__[0]
                software = Win32Platform()
                software.GL = ctypes.WinDLL(qt + "/opengl32sw.dll")
                if software.GetCurrentContext():
                    software.install(vars(platform))

        from OpenGL import GL
        from OpenGL.GL.shaders import compileProgram, compileShader

        self.gl = GL
        self.program = compileProgram(
            compileShader(VERTEX, GL.GL_VERTEX_SHADER),
            compileShader(FRAGMENT, GL.GL_FRAGMENT_SHADER),
        )
        self.vao = GL.glGenVertexArrays(1)
        GL.glBindVertexArray(self.vao)
        self.buffer = GL.glGenBuffers(1)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.buffer)
        for i in [0, 1]:
            GL.glEnableVertexAttribArray(i)
            GL.glVertexAttribPointer(i, 3, GL.GL_FLOAT, False, 24, GL.ctypes.c_void_p(i * 12))
        self.colors = GL.glGenBuffers(1)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.colors)
        GL.glVertexAttribPointer(2, 3, GL.GL_FLOAT, False, 12, GL.ctypes.c_void_p(0))
        self.flags = GL.glGenBuffers(1)
        GL.glBindBuffer(GL.GL_ARRAY_BUFFER, self.flags)
        GL.glVertexAttribPointer(3, 1, GL.GL_UNSIGNED_BYTE, False, 1, GL.ctypes.c_void_p(0))
        self.uploaded_issues = None
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glClearColor(0.082, 0.086, 0.102, 1.0)
        self.pending = self.data is not None

    def paintGL(self):
        g = self.gl
        g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
        if self.data is None:
            return
        g.glBindVertexArray(self.vao)
        if self.pending:
            g.glBindBuffer(g.GL_ARRAY_BUFFER, self.buffer)
            g.glBufferData(g.GL_ARRAY_BUFFER, self.data.nbytes, self.data, g.GL_STATIC_DRAW)
            if self.face_colors is None:
                g.glDisableVertexAttribArray(2)
            else:
                import numpy as np

                colors = np.repeat(self.face_colors, 3, axis=0).astype("f4", copy=False)
                g.glBindBuffer(g.GL_ARRAY_BUFFER, self.colors)
                g.glBufferData(g.GL_ARRAY_BUFFER, colors.nbytes, colors, g.GL_STATIC_DRAW)
                g.glEnableVertexAttribArray(2)
            self.pending = False
        if self.uploaded_issues is not self.issues:
            if self.issues is None:
                g.glDisableVertexAttribArray(3)
            else:
                import numpy as np

                flags = np.repeat(self.issues.view("u1"), 3)
                g.glBindBuffer(g.GL_ARRAY_BUFFER, self.flags)
                g.glBufferData(g.GL_ARRAY_BUFFER, flags.nbytes, flags, g.GL_STATIC_DRAW)
                g.glEnableVertexAttribArray(3)
            self.uploaded_issues = self.issues
        m = QMatrix4x4()
        m.ortho(0, self.width(), self.height(), 0, -2.0, 2.0)
        m.translate(self.width() / 2 + self.pan.x(), self.height() / 2 + self.pan.y(), 0)
        scale = self.zoom * min(self.width(), self.height())
        m.scale(scale, -scale, 1.0)
        rotation = QMatrix4x4()
        rotation.rotate(self.rot)
        g.glUseProgram(self.program)
        for key, matrix in [("mvp", m * rotation), ("rotation", rotation)]:
            g.glUniformMatrix4fv(
                g.glGetUniformLocation(self.program, key), 1, False, matrix.data()
            )
        g.glUniform1i(g.glGetUniformLocation(self.program, "wire"), int(self.wire))
        g.glUniform1f(g.glGetUniformLocation(self.program, "floorZ"), self.floor)
        g.glUniform1i(
            g.glGetUniformLocation(self.program, "heat"),
            int(self.heat and not self.wire),
        )
        transparent = (
            self.filament in ("Glass", "PETG Translucent")
            and not self.wire
            and self.issues is None
        )
        metal = self.filament in ("Aluminum", "Steel", "Brass")
        layer_count = 0.0
        if not metal and self.filament not in ("Glass", "Resin") and self.layer_height > 0:
            layer_count = self.model_span / self.layer_height
        for key, value in {
            "inspecting": self.issues is not None,
            "metallic": metal,
            "silk": self.filament == "Silk PLA",
            "carbon": self.filament == "PA-CF",
            "useParts": self.tint is None and self.face_colors is not None,
        }.items():
            g.glUniform1i(g.glGetUniformLocation(self.program, key), int(value))
        for key, value in {
            "cutoff": -sin(radians(self.angle)),
            "sectionZ": 2.0 if self.section >= 1 else self.floor * (1 - 2 * self.section),
            "gloss": self.gloss,
            "transparency": 1.0 if self.filament == "Glass" else 0.77,
            "layers": layer_count,
        }.items():
            g.glUniform1f(g.glGetUniformLocation(self.program, key), value)
        g.glUniform3f(
            g.glGetUniformLocation(self.program, "tint"),
            *(self.tint if self.tint is not None else (0.82, 0.83, 0.86)),
        )
        bed = g.glGetUniformLocation(self.program, "bed")
        g.glUniform1i(bed, 1)
        g.glDisable(g.GL_DEPTH_TEST)
        g.glDrawArrays(g.GL_TRIANGLES, 0, 6)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glUniform1i(bed, 0)
        g.glPolygonMode(
            g.GL_FRONT_AND_BACK, g.GL_LINE if self.wire and self.issues is None else g.GL_FILL
        )
        if transparent:
            # Draw the inner surface first, retaining its color behind the nearest front.
            g.glEnable(g.GL_BLEND)
            g.glBlendFuncSeparate(
                g.GL_SRC_ALPHA, g.GL_ONE_MINUS_SRC_ALPHA, g.GL_ONE, g.GL_ONE_MINUS_SRC_ALPHA
            )
            g.glEnable(g.GL_CULL_FACE)
            g.glCullFace(g.GL_FRONT)
            g.glDrawArrays(g.GL_TRIANGLES, 0, len(self.data) * 3)
            g.glClear(g.GL_DEPTH_BUFFER_BIT)
            g.glCullFace(g.GL_BACK)
        g.glDrawArrays(g.GL_TRIANGLES, 0, len(self.data) * 3)
        if transparent:
            g.glDisable(g.GL_CULL_FACE)
            g.glDisable(g.GL_BLEND)
        g.glPolygonMode(g.GL_FRONT_AND_BACK, g.GL_FILL)
        g.glUseProgram(0)

        if self.measuring:
            from .measure import draw_measurement

            draw_measurement(self)

    def set_measuring(self, enabled):
        enabled = bool(enabled and self.data is not None)
        if enabled == self.measuring:
            return
        self.measuring = enabled
        self.points.clear()
        self.press = None
        if enabled:
            self.setCursor(Qt.CrossCursor)
        else:
            self.unsetCursor()
        self.measuringChanged.emit(enabled)
        self.update()

    def home(self, view="Iso"):
        self.rot = QQuaternion.fromEulerAngles(
            *{
                "Iso": (-57, 0, -36),
                "samples": (-47, 0, -26),
                "Oben": (0, 0, 0),
                "Vorne": (-90, 0, 0),
                "Rechts": (-90, 0, -90),
            }[view]
        )
        self.fit()

    def fit(self):
        self.pan = QPointF()
        self.zoom = 0.75
        if self.data is not None:
            import numpy as np

            r = QMatrix4x4()
            r.rotate(self.rot)
            xy = (
                self.data[:, :, :3].reshape(-1, 3)
                @ np.array(r.data(), dtype="f4").reshape(4, 4)[:3, :2]
            )
            lo, hi = xy.min(axis=0), xy.max(axis=0)
            self.zoom = (
                0.8
                * min(
                    self.width() / max(float(hi[0] - lo[0]), 0.001),
                    self.height() / max(float(hi[1] - lo[1]), 0.001),
                )
                / max(1, min(self.width(), self.height()))
            )
            self.pan = QPointF(-float(lo[0] + hi[0]), float(lo[1] + hi[1])) * (
                0.5 * self.zoom * min(self.width(), self.height())
            )
        self.update()

    def mousePressEvent(self, e):
        self.last = e.position()
        if self.measuring and e.button() == Qt.LeftButton:
            self.press = self.last
            self.setFocus()

    def keyPressEvent(self, e):
        if self.measuring and e.key() == Qt.Key_Delete:
            self.points.clear()
            self.update()
            return
        super().keyPressEvent(e)

    def mouseReleaseEvent(self, e):
        if self.press is not None and e.button() == Qt.LeftButton:
            from .measure import measure_at

            if (e.position() - self.press).manhattanLength() <= 4:
                measure_at(self, e.position())
            self.press = None

    def mouseMoveEvent(self, e):
        if self.press is not None:
            if (e.position() - self.press).manhattanLength() <= 4:
                return
            self.press = None
        delta = e.position() - self.last
        self.last = e.position()
        if e.buttons() == Qt.LeftButton:
            axis = QVector3D(delta.y(), delta.x(), 0)
            self.rot = (
                QQuaternion.fromAxisAndAngle(axis.normalized(), axis.length() * 0.45) * self.rot
            ).normalized()
        else:
            self.pan += delta
        self.update()

    def mouseDoubleClickEvent(self, e):
        if not self.measuring:
            self.fit()

    def wheelEvent(self, e):
        self.magnify(1.15 ** (e.angleDelta().y() / 120), e.position())

    def magnify(self, factor, point=None):
        target = max(0.01, min(500.0, self.zoom * factor))
        if point is not None:
            pos = point - QPointF(self.width() / 2, self.height() / 2)
            self.pan = pos + (self.pan - pos) * (target / self.zoom)
        self.zoom = target
        self.update()
