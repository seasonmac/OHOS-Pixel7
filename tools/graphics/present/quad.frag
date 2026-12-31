#version 450
layout(location=0) in vec2 uv;
layout(location=0) out vec4 color;
layout(push_constant) uniform Frame { uint index; } frame;
void main() {
    bool left = uv.x < 0.5;
    bool top = uv.y < 0.5;
    vec3 base = top ? (left ? vec3(1,0,0) : vec3(0,1,0)) :
                      (left ? vec3(0,0,1) : vec3(1,1,0));
    if (length(uv - 0.5) < 0.08)
        base = frame.index < 60u ? vec3(0) : vec3(1);
    color = vec4(base, 1);
}
