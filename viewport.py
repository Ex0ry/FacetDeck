from PySide6.QtOpenGLWidgets import QOpenGLWidget
from PySide6.QtGui import QQuaternion, QMatrix4x4, QVector3D
from PySide6.QtCore import Qt, QPointF

VERTEX = """
#version 330 core
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
uniform mat4 mvp;
uniform mat4 rotation;
out vec3 n;
out vec3 world;
flat out float slope;
uniform bool bed;
uniform float floorZ;
void main(){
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
void main(){
    vec3 bg=vec3(.082,.086,.102);
    if(bed){
        float falloff=1.-smoothstep(.42,1.56,length(world.xy));
        float lines=grid(world.xy*10.)*.065+grid(world.xy*2.)*.05;
        float shadow=exp(-dot(world.xy,world.xy)*6.);
        color=vec4(bg+vec3(falloff*(.023+lines-.056*shadow)),1.);
        return;
    }
    vec3 N=normalize(n);
    if(N.z<0.) N=-N;
    vec3 L=normalize(vec3(-0.45,0.75,0.7));
    float diff=max(dot(N,L),0.);
    float rim=pow(1.-abs(N.z),3.);
    float spec=pow(max(dot(N,normalize(L+vec3(0,0,1))),0.),30.);
    vec3 pigment=heat && slope<-.7071068 && world.z>floorZ+.000001 ? vec3(1.,.34,.10) : vec3(.82,.83,.86);
    vec3 base=pigment*(.39+.56*diff+.12*N.y)+vec3(.055,.042,.026)*max(0.,N.x);
    color=vec4(wire?vec3(.49,.90,.86):base+vec3(.20*spec+.13*rim),1.);
}
"""


class View(QOpenGLWidget):
    def __init__(self):
        super().__init__()
        self.data = None
        self.pending = False
        self.wire = False
        self.heat = False
        self.floor = -0.5
        self.home()

    def initializeGL(self):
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
            GL.glVertexAttribPointer(
                i, 3, GL.GL_FLOAT, False, 24, GL.ctypes.c_void_p(i * 12)
            )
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
            g.glBufferData(
                g.GL_ARRAY_BUFFER, self.data.nbytes, self.data, g.GL_STATIC_DRAW
            )
            self.pending = False
        m = QMatrix4x4()
        m.ortho(0, self.width(), self.height(), 0, -2.0, 2.0)
        m.translate(
            self.width() / 2 + self.pan.x(), self.height() / 2 + self.pan.y(), 0
        )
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
        bed = g.glGetUniformLocation(self.program, "bed")
        g.glUniform1i(bed, 1)
        g.glDisable(g.GL_DEPTH_TEST)
        g.glDrawArrays(g.GL_TRIANGLES, 0, 6)
        g.glEnable(g.GL_DEPTH_TEST)
        g.glUniform1i(bed, 0)
        g.glPolygonMode(g.GL_FRONT_AND_BACK, g.GL_LINE if self.wire else g.GL_FILL)
        g.glDrawArrays(g.GL_TRIANGLES, 0, len(self.data) * 3)
        g.glPolygonMode(g.GL_FRONT_AND_BACK, g.GL_FILL)
        g.glUseProgram(0)

    def home(self, view="Iso"):
        self.rot = QQuaternion.fromEulerAngles(
            *{
                "Iso": (-57, 0, -36),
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

    def mouseMoveEvent(self, e):
        delta = e.position() - self.last
        self.last = e.position()
        if e.buttons() == Qt.LeftButton:
            axis = QVector3D(delta.y(), delta.x(), 0)
            self.rot = (
                QQuaternion.fromAxisAndAngle(axis.normalized(), axis.length() * 0.45)
                * self.rot
            ).normalized()
        else:
            self.pan += delta
        self.update()

    def mouseDoubleClickEvent(self, e):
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
