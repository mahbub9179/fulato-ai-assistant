/** A person's own shader: GLSL with `vec4 fx(vec2 uv)`, a `mainImage` function as shader sites use, or simple WGSL, which is rewritten as GLSL here. */
const T: Record<string, string> = { f32: 'float', i32: 'int', u32: 'uint', bool: 'bool', vec2f: 'vec2', vec3f: 'vec3', vec4f: 'vec4', 'vec2<f32>': 'vec2', 'vec3<f32>': 'vec3', 'vec4<f32>': 'vec4', 'vec2<i32>': 'ivec2', mat2x2f: 'mat2', mat3x3f: 'mat3', mat4x4f: 'mat4', 'mat2x2<f32>': 'mat2', 'mat3x3<f32>': 'mat3', 'mat4x4<f32>': 'mat4' }
const ty = (s: string) => T[s.replace(/\s+/g, '')] || s.trim()
export const isWGSL = (s: string) => /\bfn\s+\w+\s*\(/.test(s)
export function fromWGSL(src: string): string {
  let s = src.replace(/@\w+(\([^)]*\))?\s*/g, '')
  s = s.replace(/\bfn\s+(\w+)\s*\(([^)]*)\)\s*(?:->\s*([\w<>\s]+?))?\s*\{/g, (_, n, a, r) => `${r ? ty(r) : 'void'} ${n}(${a.split(',').filter((x: string) => x.trim()).map((x: string) => { const [k, t] = x.split(':'); return `${ty(t || 'f32')} ${k.trim()}` }).join(',')}){`)
  // a value without a type gets the type its text shows: a constructor's own, otherwise a plain number
  s = s.replace(/\b(let|var|const)\s+(\w+)\s*(?::\s*([\w<>]+))?\s*=\s*([^;]+);/g, (_, _k, n, t, v) => { const m = /^\s*(vec[234]f|vec[234]<f32>|mat\dx\df|i32|u32|bool)\s*\(/.exec(v), sw = /\.([xyzwrgba]{2,4})\s*$/.exec(v); return `${t ? ty(t) : m ? ty(m[1]) : /^\s*A\(/.test(v) ? 'vec4' : /^\s*(true|false)\s*$/.test(v) ? 'bool' : sw ? `vec${sw[1].length}` : 'float'} ${n}=${v};` })
  return s.replace(/\b(vec[234]<f32>|vec2<i32>|mat\dx\d<f32>|vec[234]f|mat\dx\df|f32|i32|u32)\b(?=\s*\()/g, (x) => ty(x)).replace(/\bselect\(([^,]+),([^,]+),([^()]+)\)/g, '(($3)?($2):($1))').replace(/\binverseSqrt\b/g, 'inversesqrt').replace(/\batan2\b/g, 'atan').replace(/\bfract\b/g, 'fract')
}
export const START = `// uv: 0..1 from the top left. A(uv) is the picture, T the seconds, R the size in pixels.
// p_a p_b p_c p_d are the four sliders, p_col the color. Colors are premultiplied.
vec4 fx(vec2 uv) {
  float wave = sin(uv.y * 40. + T * 4.) * .01 * p_a;
  vec4 c = A(uv + vec2(wave, 0.));
  c.rgb = mix(c.rgb, c.rgb * p_col * 1.6, p_b);
  return c;
}`
export function shaderOf(src: string): string {
  let s = isWGSL(src) ? fromWGSL(src) : src
  s = s.replace(/^\s*#version.*$/gm, '').replace(/^\s*precision\s+\w+\s+\w+\s*;/gm, '').replace(/\buniform\s+[^;]+;/g, '')
  const site = /\bvoid\s+mainImage\s*\(/.test(s)
  return `#define iTime T\n#define iResolution vec3(R,1.)\n#define iChannel0 tA\n#line 1\n${s}\n${site ? 'vec4 fx(vec2 uv){vec4 c=vec4(0.);mainImage(c,vec2(uv.x,1.-uv.y)*R);c=clamp(c,0.,1.);return vec4(c.rgb,1.);}' : ''}`
}
