#include <EGL/egl.h>
#include <GLES3/gl3.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

#define CHECK(x)                                                               \
  do {                                                                         \
    if (!(x)) {                                                                \
      fprintf(stderr, "%s failed EGL=%x GL=%x\n", #x, eglGetError(),           \
              glGetError());                                                   \
      return 1;                                                                \
    }                                                                          \
  } while (0)

static GLuint shader(GLenum type, const char *source) {
  GLuint s = glCreateShader(type);
  glShaderSource(s, 1, &source, NULL);
  glCompileShader(s);
  GLint ok;
  glGetShaderiv(s, GL_COMPILE_STATUS, &ok);
  if (!ok) {
    char log[512] = {0};
    glGetShaderInfoLog(s, sizeof log, NULL, log);
    fprintf(stderr, "%s\n", log);
    return 0;
  }
  return s;
}

static int format_test(GLenum format, const char *name) {
  GLuint fb, rb;
  glGenFramebuffers(1, &fb);
  glBindFramebuffer(GL_FRAMEBUFFER, fb);
  glGenRenderbuffers(1, &rb);
  glBindRenderbuffer(GL_RENDERBUFFER, rb);
  glRenderbufferStorage(GL_RENDERBUFFER, format, 64, 64);
  glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0,
                            GL_RENDERBUFFER, rb);
  CHECK(glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE);
  const int fp = format == GL_RGBA16F;
  const int rgb = format == GL_RGB565;
  const int bits[] = {GL_RED_BITS, GL_GREEN_BITS, GL_BLUE_BITS, GL_ALPHA_BITS};
  GLint width[4];
  for (int i = 0; i < 4; i++)
    glGetIntegerv(bits[i], &width[i]);
  printf("%s bits %d %d %d %d\n", name, width[0], width[1], width[2], width[3]);
  CHECK(width[0] == (fp    ? 16
                     : rgb ? 5
                           : 10) &&
        width[1] == (rgb ? 6 : width[0]) && width[2] == width[0] &&
        width[3] == (fp    ? 16
                     : rgb ? 0
                           : 2));
  for (int i = 0; i < 4; i++) {
    const GLfloat expected[4] = {fp ? 1.5f + i : i / 3.f, 0.5f,
                                 fp ? -0.25f : 1.f - i / 3.f,
                                 rgb ? 1.f : i / 3.f};
    glClearBufferfv(GL_COLOR, 0, expected);
    static float floats[64 * 64 * 4];
    static unsigned char bytes[64 * 64 * 4];
    if (fp)
      glReadPixels(0, 0, 64, 64, GL_RGBA, GL_FLOAT, floats);
    else
      glReadPixels(0, 0, 64, 64, GL_RGBA, GL_UNSIGNED_BYTE, bytes);
    CHECK(glGetError() == GL_NO_ERROR);
    for (int j = 0; j < 64 * 64 * 4; j++) {
      float actual = fp ? floats[j] : bytes[j] / 255.f;
      float tolerance = fp ? 0.001f : rgb ? 0.02f : 0.005f;
      CHECK(fabsf(actual - expected[j % 4]) <= tolerance);
    }
  }
  glBindFramebuffer(GL_FRAMEBUFFER, 0);
  glDeleteRenderbuffers(1, &rb);
  glDeleteFramebuffers(1, &fb);
  printf("%s verified 4 x 64 x 64\n", name);
  return 0;
}

int main(void) {
  alarm(25);
  setbuf(stdout, NULL);
  EGLDisplay d = eglGetDisplay(EGL_DEFAULT_DISPLAY);
  CHECK(d != EGL_NO_DISPLAY);
  CHECK(eglInitialize(d, NULL, NULL));
  printf("EGL %s %s\n", eglQueryString(d, EGL_VENDOR),
         eglQueryString(d, EGL_VERSION));
  EGLint attrs[] = {EGL_SURFACE_TYPE,
                    EGL_PBUFFER_BIT,
                    EGL_RENDERABLE_TYPE,
                    EGL_OPENGL_ES3_BIT,
                    EGL_RED_SIZE,
                    8,
                    EGL_GREEN_SIZE,
                    8,
                    EGL_BLUE_SIZE,
                    8,
                    EGL_ALPHA_SIZE,
                    8,
                    EGL_NONE};
  EGLConfig config;
  EGLint n;
  CHECK(eglChooseConfig(d, attrs, &config, 1, &n) && n);
  EGLint ca[] = {EGL_CONTEXT_CLIENT_VERSION, 3, EGL_NONE};
  EGLContext ctx = eglCreateContext(d, config, EGL_NO_CONTEXT, ca);
  CHECK(ctx != EGL_NO_CONTEXT);
  EGLint size[] = {EGL_WIDTH, 256, EGL_HEIGHT, 256, EGL_NONE};
  EGLSurface surface = eglCreatePbufferSurface(d, config, size);
  CHECK(surface != EGL_NO_SURFACE);
  CHECK(eglMakeCurrent(d, surface, surface, ctx));
  const char *gpu = (const char *)glGetString(GL_RENDERER);
  printf("GL %s %s\n", gpu, glGetString(GL_VERSION));
  CHECK(gpu && strstr(gpu, "Mali"));
  GLuint vs = shader(GL_VERTEX_SHADER, "#version 300 es\n"
                                       "void main(){vec2 "
                                       "p=vec2((gl_VertexID<<1)&2,gl_VertexID&"
                                       "2);gl_Position=vec4(p*2.-1.,0.,1.);}");
  GLuint fs = shader(GL_FRAGMENT_SHADER,
                     "#version 300 es\n"
                     "precision highp float; precision highp int; uniform int "
                     "frame; out vec4 color;"
                     "void main(){ivec2 p=ivec2(gl_FragCoord.xy);"
                     "color=vec4(p.x,p.y,p.x^p.y^frame,255)/255.;}");
  CHECK(vs && fs);
  GLuint program = glCreateProgram();
  glAttachShader(program, vs);
  glAttachShader(program, fs);
  glLinkProgram(program);
  GLint linked;
  glGetProgramiv(program, GL_LINK_STATUS, &linked);
  CHECK(linked);
  glUseProgram(program);
  GLint frame = glGetUniformLocation(program, "frame");
  CHECK(frame >= 0);
  glDisable(GL_DITHER);
  static unsigned char pixels[256][256][4];
  for (int f = 0; f < 32; f++) {
    glUniform1i(frame, f);
    glDrawArrays(GL_TRIANGLES, 0, 3);
    glReadPixels(0, 0, 256, 256, GL_RGBA, GL_UNSIGNED_BYTE, pixels);
    CHECK(glGetError() == GL_NO_ERROR);
    for (int y = 0; y < 256; y++)
      for (int x = 0; x < 256; x++) {
        unsigned char *p = pixels[y][x];
        CHECK(p[0] == x && p[1] == y && p[2] == (x ^ y ^ f) && p[3] == 255);
      }
  }
  int failures = format_test(GL_RGB565, "RGB565");
  failures += format_test(GL_RGB10_A2, "RGB10_A2");
  failures += format_test(GL_RGBA16F, "RGBA16F");
  glDeleteProgram(program);
  glDeleteShader(vs);
  glDeleteShader(fs);
  CHECK(eglMakeCurrent(d, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT));
  CHECK(eglDestroySurface(d, surface));
  CHECK(eglDestroyContext(d, ctx));
  CHECK(eglTerminate(d));
  puts("GLES verified 32 x 256 x 256 RGBA8");
  return failures;
}
