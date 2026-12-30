from math import radians, sin

from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QMatrix4x4, QQuaternion, QVector3D
from PySide6.QtOpenGLWidgets import QOpenGLWidget


class View(QOpenGLWidget):
    measuringChanged = Signal(bool)
    surfacePicked = Signal(object)

    def __init__(self):
        super().__init__()
        fmt = self.format()
        fmt.setStencilBufferSize(8)
        self.setFormat(fmt)
        self._data = None
        self.picking_surface = False
        self.motion = QTimer(self)
        self.motion.setSingleShot(True)
        self.motion.timeout.connect(self.update)
        self.preview = None
        self.blitter = None
        self.pending = False
        self.wire = False
        self.heat = False
        self.issues = None
        self.floor = -0.5
        self.angle = 45
        self.section = 1.0
        self.tint = (0.82, 0.83, 0.86)
        self.gloss = 0.35
        self.filament = "PLA"
        self.face_colors = None
        self.part_ranges = None
        self.layer_height = 0.2
        self.model_span = 1.0
        self.measuring = False
        self.points = []
        self.press = None
        self.home()

    @property
    def data(self):
        return self._data

    @data.setter
    def data(self, value):
        if self._data is value:
            return
        self._data = value
        self.motion.stop()
        self.press = None
        self.points.clear()
        if self.measuring or self.picking_surface:
            from .measure import prepare_pick

            prepare_pick(self)
        elif getattr(self, "_pick_job", None) is not None:
            from .measure import clear_pick

            clear_pick(self)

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

        from .budgets import gpu_budget
        from .rendercache import MeshCache
        from .section import FRAGMENT, VERTEX

        self.gl = GL
        self.cache = MeshCache(gpu_budget(GL))
        self.context().aboutToBeDestroyed.connect(self._release_gl)
        self.program = compileProgram(
            compileShader(VERTEX, GL.GL_VERTEX_SHADER),
            compileShader(FRAGMENT, GL.GL_FRAGMENT_SHADER),
        )
        GL.glEnable(GL.GL_DEPTH_TEST)
        GL.glClearColor(0.082, 0.086, 0.102, 1.0)
        self.pending = self.data is not None

    def _release_gl(self):
        self.makeCurrent()
        self.cache.clear(self.gl)
        self.gl.glDeleteProgram(self.program)
        self.preview = None
        if self.blitter:
            self.blitter.destroy()
            self.blitter = None
        self.doneCurrent()

    def _motion_preview(self):
        from PySide6.QtOpenGL import QOpenGLFramebufferObject, QOpenGLTextureBlitter

        # A single-sample color + depth target preserves closed surfaces and all
        # per-face attributes while reducing raster work on high-DPI displays.
        size = self.size() * (self.devicePixelRatioF() * 0.6)
        if self.preview is None or self.preview.size() != size:
            self.preview = QOpenGLFramebufferObject(size, QOpenGLFramebufferObject.Depth)
        if self.blitter is None:
            self.blitter = QOpenGLTextureBlitter()
            if not self.blitter.create():
                self.blitter = None
                return False
        return self.preview.isValid() and self.preview.bind()

    def paintGL(self):
        g = self.gl
        if self.data is None:
            g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
            self.cache.trim(g)
            return
        preview = self.motion.isActive() and self.section >= 1 and self._motion_preview()
        if preview:
            g.glViewport(0, 0, self.preview.width(), self.preview.height())
        g.glClear(g.GL_COLOR_BUFFER_BIT | g.GL_DEPTH_BUFFER_BIT)
        self.cache.bind(g, self.data, self.face_colors, self.issues)
        self.pending = False
        self._draw_scene()
        if preview:
            g.glBindFramebuffer(g.GL_FRAMEBUFFER, self.defaultFramebufferObject())
            size = self.size() * self.devicePixelRatioF()
            g.glViewport(0, 0, size.width(), size.height())
            g.glDisable(g.GL_DEPTH_TEST)
            self.blitter.bind()
            self.blitter.blit(
                self.preview.texture(), QMatrix4x4(), self.blitter.Origin.OriginBottomLeft
            )
            self.blitter.release()
            g.glEnable(g.GL_DEPTH_TEST)

        if self.measuring:
            from .measure import draw_measurement

            draw_measurement(self)

    def _draw_scene(self):
        g = self.gl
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
        g.glUniform4i(
            g.glGetUniformLocation(self.program, "selection"),
            *(self.part_ranges or (0, 0, 0, 0)),
        )
        g.glUniform1f(g.glGetUniformLocation(self.program, "floorZ"), self.floor)
        g.glUniform1i(
            g.glGetUniformLocation(self.program, "heat"),
            int(self.heat and not self.wire),
        )
        transparent = (
            self.filament in ("Glass", "PETG Translucent")
            and not self.wire
            and self.issues is None
            and self.section >= 1
        )
        metal = self.filament in ("Aluminum", "Steel", "Brass")
        layer_count = 0.0
        if self.layer_height > 0:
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
            "transparency": (1.0 if self.filament == "Glass" else 0.77) if transparent else 0.0,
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
        if self.section < 1:
            g.glEnable(g.GL_CLIP_DISTANCE0)
        if self.section < 1 and not self.wire:
            from .section import draw_section

            draw_section(g, self.program, len(self.data) * 3)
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
        if self.section < 1:
            g.glDisable(g.GL_CLIP_DISTANCE0)
        g.glUseProgram(0)

    def set_measuring(self, enabled):
        enabled = bool(enabled and self.data is not None)
        if enabled == self.measuring:
            return
        self.measuring = enabled
        self.points.clear()
        self.press = None
        if enabled:
            from .measure import prepare_pick

            prepare_pick(self)
            self.setCursor(Qt.CrossCursor)
        else:
            self.unsetCursor()
        self.measuringChanged.emit(enabled)
        self.update()

    def home(self, view="Iso"):
        from .rendercache import ANGLES

        self.rot = QQuaternion.fromEulerAngles(*ANGLES[view])
        self.fit()

    def fit(self):
        self.pan = QPointF()
        self.zoom = 0.75
        if self.data is not None:
            from .rendercache import projected_bounds

            lo, hi = projected_bounds(self.data, self.rot)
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
        self.setFocus()
        self.last = e.position()
        if (self.measuring or self.picking_surface) and e.button() == Qt.LeftButton:
            self.press = self.last

    def keyPressEvent(self, e):
        if self.measuring and e.key() == Qt.Key_Delete:
            self.points.clear()
            self.update()
            return
        super().keyPressEvent(e)

    def mouseReleaseEvent(self, e):
        if self.press is not None and e.button() == Qt.LeftButton:
            click = (e.position() - self.press).manhattanLength() <= 4
            self.press = None
            if click and self.data is not None:
                if self.picking_surface:
                    self.surfacePicked.emit(e.position())
                elif self.measuring:
                    from .measure import measure_at

                    measure_at(self, e.position())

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
        self._moving()
        self.update()

    def _moving(self):
        if self.data is not None and len(self.data) >= 200_000 and self.section >= 1:
            self.motion.start(140)

    def mouseDoubleClickEvent(self, e):
        self.press = None
        if e.modifiers() & Qt.ShiftModifier and e.button() == Qt.LeftButton:
            self.magnify(2, e.position())
        elif not self.measuring and not self.picking_surface:
            self.fit()

    def wheelEvent(self, e):
        self.magnify(1.15 ** (e.angleDelta().y() / 120), e.position())

    def magnify(self, factor, point=None):
        target = max(0.01, min(500.0, self.zoom * factor))
        if point is not None:
            pos = point - QPointF(self.width() / 2, self.height() / 2)
            self.pan = pos + (self.pan - pos) * (target / self.zoom)
        self._moving()
        self.zoom = target
        self.update()
