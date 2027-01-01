// Season, weather and hour: the light, the sky and what falls from it. Decoration: it is chosen by the person and says nothing about the library.
// Owner: art. The names below are used by the campus and do not change. The colours of each hour are in art-sky.ts.
//
// Everything that moves is one instanced mesh and the position of each piece is worked out by the graphics card from one number, the time: a
// frame writes that number and nothing else. The movement goes in small jumps, as pixel art does, all of the same size and as many a second as
// `rate` says, however often step() is called; it says when there was one.
import {
  AmbientLight, BufferGeometry, Color, DirectionalLight, DoubleSide, Float32BufferAttribute, Fog, Group, HemisphereLight, InstancedMesh, Matrix4, Mesh, PlaneGeometry,
  ShaderMaterial, SRGBColorSpace, Vector2, Vector3, type Scene as World,
} from '../../vendor/three.module.js'
import { mix, skyAt, type Rgb } from './art-sky.js'

export type Season = 'spring' | 'summer' | 'autumn' | 'winter'
export type Weather = 'clear' | 'cloudy' | 'rain' | 'snow' | 'fog'
export interface Air { season: Season; weather: Weather; hour: number; still: boolean; low: boolean; theme: 'dark' | 'light' }     // hour 0..23; still: nothing moves
export interface Ambient {
  apply(air: Air): void                                         // it can be called many times
  step(seconds: number): boolean                                // moves what moves; true when it has to be drawn again
  readonly every: number                                        // seconds between two of its jumps; 0 when nothing moves
  dispose(): void
}
/** Hours that look like their name in the four seasons. */
export const MOMENTS = { dawn: 7, day: 13, dusk: 18, night: 22 } as const
/** How much the lamps and the windows shine, 0 to 1. */
export const lampsAt = (air: Air): number => skyAt(air).lamps

// --- the sky: five bands with an ordered dither between them, stars, a moon and clouds, all on a grid of big points ------------------------
const SKY_VERTEX = `
uniform float model;                                            // 1.0 when the place is seen from far away, as a model on a table
varying vec3 vRay; varying float vFlat;
void main() {
  vFlat = model;
  vec4 far = inverse(projectionMatrix) * vec4(position.xy, 1.0, 1.0);
  vRay = vFlat > 0.5 ? vec3(position.xy, 0.0) : transpose(mat3(viewMatrix)) * (far.xyz / far.w);
  gl_Position = vec4(position.xy, 1.0, 1.0);
}`
const SKY_FRAGMENT = `
uniform vec3 bands[5]; uniform vec3 cloud; uniform vec3 disc; uniform vec3 toward; uniform vec2 cover; uniform float night, time, point;
varying vec3 vRay; varying float vFlat;
float hash(vec2 p) { vec3 q = fract(vec3(p.xyx) * 0.1031); q += dot(q, q.yzx + 33.33); return fract((q.x + q.y) * q.z); }
float bayer(vec2 p) { vec2 a = mod(floor(p), 2.0), b = mod(floor(p / 2.0), 2.0); return (mod(2.0 * a.y + 3.0 * a.x, 4.0) * 4.0 + mod(2.0 * b.y + 3.0 * b.x, 4.0) + 0.5) / 16.0; }
float field(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f); return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y); }
void main() {
  vec2 cell; float high; vec2 off;                              // the point of the grid, its height (0 horizon, 1 above) and how far it is from the moon, in points
  if (vFlat > 0.5) {                                            // seen as a model: the sky is a sheet behind it
    cell = floor(gl_FragCoord.xy / point);
    vec2 middle = (cell + 0.5) * point - gl_FragCoord.xy, one = vec2(dFdx(vRay.x), dFdy(vRay.y)), at = vRay.xy + one * middle;
    high = at.y * 0.5 + 0.5;
    off = floor((at - vec2(0.74, 0.7)) / one / point);
  } else {                                                      // seen from inside: the grid is fixed to the world and turns with it
    vec3 r = normalize(vRay);
    cell = floor(vec2(atan(r.z, r.x), asin(clamp(r.y, -1.0, 1.0))) * 260.0);
    high = clamp(cell.y / 260.0 * 1.25 + 0.04, 0.0, 1.0);
    vec3 s = normalize(toward);
    off = cell - floor(vec2(atan(s.z, s.x), asin(s.y) * 0.8) * 260.0);
  }
  float grain = bayer(cell), s = (1.0 - high) * 4.0, k = min(floor(s), 3.0), f = smoothstep(0.18, 0.82, s - k);
  vec3 color = f > grain ? bands[int(k) + 1] : bands[int(k)];
  if (night > 0.5 && high > 0.3 && cover.x < 0.5) { float n = hash(cell); if (n > 0.9975) color = mix(color, vec3(0.93, 0.95, 0.96), n > 0.9991 ? 0.95 : 0.42); }
  float d = length(off + 0.5);
  if (vFlat < 0.5 || night > 0.5) {
    float size = night > 0.5 ? 9.0 : 13.0;
    if (d < size && cover.x < 0.7) { bool dent = night > 0.5 && length(off - vec2(3.5, 2.5)) < 7.5; color = dent ? mix(color, disc, 0.16) : (d > size - 2.0 && grain > 0.5) ? mix(color, disc, 0.6) : disc; }
    else if (d < size * 2.0 && cover.x < 0.7 && grain > 0.55 + 0.45 * (d - size) / size) color = mix(color, disc, 0.3);
  }
  if (cover.y > 0.0 && (vFlat < 0.5 || high > 0.34)) {                                          // clouds: the same field at two sizes, cut in two tones
    vec2 q = floor(cell / 2.0) * vec2(0.021, 0.06) + vec2(time * 0.006, 0.0);
    float body = field(q) * 0.62 + field(q * 2.7 + 7.0) * 0.38, edge = 1.0 - cover.x * 0.62 - 0.18 * high, lid = field(q + vec2(0.0, 0.16)) * 0.62 + field((q + vec2(0.0, 0.16)) * 2.7 + 7.0) * 0.38;
    if (vFlat > 0.5) edge += max(0.0, 0.6 - high);
    if (body > edge + (grain - 0.5) * 0.05 && high > 0.1) color = mix(color, lid > edge + 0.02 ? mix(cloud, bands[3], 0.55) : cloud, cover.y);
  }
  gl_FragColor = vec4(color, 1.0);
}`

// --- what falls: rain, snow, petals and leaves, fireflies and banks of mist ------------------------------------------------------------------
const FALL_VERTEX = `
uniform float time, kind, close; uniform vec3 middle, room, wind; uniform vec2 size;
varying vec2 vUv; varying float vSeed, vShine;
float hash(float n) { return fract(sin(n * 127.1) * 43758.5453); }
void main() {
  vec3 o = instanceMatrix[3].xyz;                               // where it starts, -1..1, and its own number, 0..1
  float seed = instanceMatrix[0].x, turn = seed * 6.2831;
  vec3 p = o * room;
  vUv = uv; vSeed = seed; vShine = 1.0;
  vec2 s = size;
  bool lying = false;
  if (kind < 0.5) {                                             // rain; one in seven is the splash on the ground
    if (seed > 0.86) { float n = time * 2.5 + seed * 40.0, i = floor(n); p = vec3(hash(i + seed) * 2.0 - 1.0, 0.0, hash(i * 1.7 + seed) * 2.0 - 1.0) * room; lying = true; s = vec2(size.x * (1.5 + 3.5 * fract(n)), size.x * 1.1); vShine = 1.0 - fract(n); }
    else p += wind * time * (0.85 + 0.3 * seed);
  } else if (kind < 1.5) { p += wind * time * (0.7 + 0.6 * seed); p.xz += vec2(sin(time * 0.9 + turn), cos(time * 0.7 + turn)) * size.x * 3.0; s *= 0.7 + 0.8 * fract(seed * 7.0); }
  else if (kind < 2.5) { p += wind * time * (0.7 + 0.6 * seed); p.xz += vec2(sin(time * 1.3 + turn), cos(time + turn)) * size.x * 4.0; s.x *= 0.35 + 0.65 * abs(cos(time * 2.0 + turn)); }
  else if (kind < 3.5) { p += vec3(sin(time * 0.5 + turn), sin(time * 0.8 + turn * 3.0) * 0.4, cos(time * 0.37 + turn * 2.0)) * size.x * 14.0; vShine = smoothstep(0.1, 0.8, sin(time * 1.6 + turn * 5.0)); }
  else { p += wind * time; s *= 0.7 + 0.6 * fract(seed * 5.0); }
  p.xz = middle.xz + mod(p.xz - middle.xz + room.xz, room.xz * 2.0) - room.xz;      // it goes out on one side and comes in on the other
  p.y = lying ? size.x : kind > 2.5 ? (0.5 + 0.5 * o.y) * room.y + size.y * 0.5 : mod(p.y + room.y, room.y * 2.0) * 0.5;
  vec4 v = viewMatrix * vec4(p, 1.0);
  if (projectionMatrix[3][3] < 0.5) s *= v.z > -3.0 ? 0.0 : min(1.0, -v.z / close);      // not in the eyes of the person, and never a big white block
  if (kind < 0.5 && !lying) { vec3 a = mat3(viewMatrix) * normalize(wind); vec2 side = normalize(vec2(-a.y, a.x) + vec2(1e-4, 0.0)); v.xyz += a * position.y * s.y; v.xy += side * position.x * s.x; }
  else v.xy += position.xy * s;
  gl_Position = projectionMatrix * v;
}`
const FALL_FRAGMENT = `
uniform vec3 one, two; uniform float kind, strong, point;
varying vec2 vUv; varying float vSeed, vShine;
float bayer(vec2 p) { vec2 a = mod(floor(p), 2.0), b = mod(floor(p / 2.0), 2.0); return (mod(2.0 * a.y + 3.0 * a.x, 4.0) * 4.0 + mod(2.0 * b.y + 3.0 * b.x, 4.0) + 0.5) / 16.0; }
void main() {
  float a = strong * vShine;
  if (kind > 3.5) {                                             // mist: long ovals that end in points
    vec2 c = (vUv - 0.5) * 2.0; c.y += 0.25 * sin(c.x * 5.0 + vSeed * 20.0);
    if (1.0 - dot(c, c) < bayer(gl_FragCoord.xy / point) * 0.9) discard;
  }
  if (kind > 2.5 && kind < 3.5) { float d = length(vUv - 0.5) * 2.0; if (d > 0.3) { if (1.0 - d < bayer(gl_FragCoord.xy / point) * 0.9) discard; a *= 0.45; } }
  if (a < 0.03) discard;
  gl_FragColor = vec4(mix(one, two, step(0.5, fract(vSeed * 13.0))), a);
}`
const MOST = 560, NEAR_S = 0.004                                // a jump comes with the nearest picture
// `rate`: jumps a second, the ones that have always been seen at 60 Hz: 15 of the rain, 10 of the mist and the fireflies, and about 12 of the others, which came after 4 or 6 pictures of
// the screen without any order and now come after 5. How fast it falls is in `wind` and does not depend on them.
interface Falling { kind: number; count: number; rate: number; one: number; two: number; strong: number; high: number; wind: Rgb; size: [number, number] }     // sizes and winds for a place of radius 60
const RAIN: Falling = { kind: 0, count: MOST, rate: 15, one: 0xd6e6ef, two: 0xa9c4d6, strong: 0.5, high: 0.75, wind: [-9, -62, 4], size: [0.17, 2.6] }
const SNOW: Falling = { kind: 1, count: 520, rate: 12, one: 0xffffff, two: 0xe3edf4, strong: 0.95, high: 0.75, wind: [-2.2, -6.5, 1.2], size: [0.5, 0.5] }
const MIST: Falling = { kind: 4, count: 16, rate: 10, one: 0xe8eeee, two: 0xd7e0e3, strong: 0.5, high: 0.07, wind: [-1.3, 0, 0.3], size: [34, 4.6] }
const PETALS: Falling = { kind: 2, count: 44, rate: 12, one: 0xf3dbe6, two: 0xd9b6d6, strong: 1, high: 0.35, wind: [-3, -2.6, 1], size: [0.48, 0.34] }
const LEAVES: Falling = { kind: 2, count: 52, rate: 12, one: 0xc98f55, two: 0xa8625a, strong: 1, high: 0.35, wind: [-3.6, -3.2, 1.4], size: [0.6, 0.44] }
const FIREFLIES: Falling = { kind: 3, count: 36, rate: 10, one: 0xf5d58e, two: 0xdfe6a0, strong: 0.95, high: 0.1, wind: [0, -1, 0], size: [1.1, 1.1] }

const plain = (hex: number) => new Color().setHex(hex, '')     // these two shaders write the colour of the screen as it is
const paint = (c: Rgb) => new Color(c[0] / 255, c[1] / 255, c[2] / 255)
const lit = (c: Rgb) => new Color().setRGB(c[0] / 255, c[1] / 255, c[2] / 255, SRGBColorSpace)

/** `radius` is how far from the centre the place goes; `outside` is false in a room seen from inside its walls. */
export function ambient(world: World, place: { radius: number; outside: boolean }): Ambient {
  const all = new Group(), key = new DirectionalLight(0xffffff, 1), fill = new HemisphereLight(0xffffff, 0x888888, 1), even = new AmbientLight(0xffffff, 0.3), R = place.radius
  const wide = R * (place.outside ? 1.1 : 1.05), dots = place.outside ? 2048 : 1024
  key.shadow.mapSize.set(dots, dots)
  Object.assign(key.shadow.camera, { left: -wide, right: wide, top: wide, bottom: -wide, near: R * 0.5, far: R * 6 })
  key.shadow.bias = -0.0008
  key.shadow.normalBias = wide / dots * 3
  all.add(key, key.target, fill, even)
  world.add(all)

  let time = 0, wait = 0, beat = 0                              // beat: seconds between two jumps; 0 when nothing moves
  let sky: Mesh | null = null, fall: InstancedMesh | null = null, thick = 0, thin = 0
  if (place.outside) {
    const sheet = new BufferGeometry()
    sheet.setAttribute('position', new Float32BufferAttribute([-1, -1, 0, 3, -1, 0, -1, 3, 0], 3))
    sky = new Mesh(sheet, new ShaderMaterial({ vertexShader: SKY_VERTEX, fragmentShader: SKY_FRAGMENT, depthTest: false, depthWrite: false, fog: false,
      uniforms: { bands: { value: [0, 0, 0, 0, 0].map(() => new Color()) }, cloud: { value: new Color() }, disc: { value: new Color() }, toward: { value: new Vector3() }, cover: { value: new Vector2() }, night: { value: 0 }, time: { value: 0 }, point: { value: 3 }, model: { value: 1 } } }))
    fall = new InstancedMesh(new PlaneGeometry(1, 1), new ShaderMaterial({ vertexShader: FALL_VERTEX, fragmentShader: FALL_FRAGMENT, transparent: true, depthWrite: false, side: DoubleSide, fog: false,
      uniforms: { time: { value: 0 }, kind: { value: 0 }, close: { value: 3 }, middle: { value: new Vector3() }, room: { value: new Vector3(R, R, R) }, wind: { value: new Vector3(0, -1, 0) }, size: { value: new Vector2(1, 1) }, one: { value: new Color() }, two: { value: new Color() }, strong: { value: 1 }, point: { value: 3 } } }), MOST)
    const at = new Matrix4(), own = (n: number) => { const x = Math.sin(n * 12.9898 + 4.1) * 43758.5453; return x - Math.floor(x) }
    for (let i = 0; i < MOST; i++) fall.setMatrixAt(i, at.makeScale(own(i + 0.7), 1, 1).setPosition(own(i) * 2 - 1, own(i * 2 + 0.3) * 2 - 1, own(i * 3 + 0.6) * 2 - 1))
    for (const m of [sky, fall]) { m.frustumCulled = false; m.raycast = () => {}; all.add(m) }
    sky.renderOrder = -1000
    fall.renderOrder = 1000
    fall.visible = false
    world.fog = new Fog(0xffffff, 1, 10)
    // It is drawn before anything else, so that here is where the camera is known: how far the fog begins, and where it rains.
    sky.onBeforeRender = (renderer: any, _w: any, camera: any) => {
      const u = (sky!.material as any).uniforms, v = (fall!.material as any).uniforms, fog = world.fog as any, far = Math.max(0, -camera.matrixWorldInverse.elements[14])      // the depth of the centre
      // 1: from far away, with or without perspective; 0: from inside. A camera that travels between both goes through the values in the middle.
      const k = camera.isOrthographicCamera ? 1 : Math.min(1, Math.max(0, (camera.position.length() / R - 0.9) / 0.8)), flat = k > 0.5
      u.model.value = flat ? 1 : 0
      u.point.value = v.point.value = Math.max(2, Math.round(3 * renderer.getPixelRatio()))
      fog.near = k * (far + thin * R) + (1 - k) * (thin * 0.22 + 0.3) * R
      fog.far = k * (far + thick * R) + (1 - k) * thick * 0.75 * R
      const near = flat ? 1 : v.kind.value === 4 ? 0.5 : 0.24                           // from inside, all of it falls around the person
      v.close.value = flat ? Math.max(3, far / 3) : 3
      v.middle.value.set(flat ? 0 : camera.position.x, 0, flat ? 0 : camera.position.z)
      v.room.value.set(R * near, R * now.high * (flat || now.kind > 2 ? 1 : 0.5), R * near)
      v.size.value.set(now.size[0], now.size[1]).multiplyScalar(R / 60 * (flat ? 1 : now.kind === 4 ? 0.45 : 0.17))
      v.wind.value.set(now.wind[0], now.wind[1], now.wind[2]).multiplyScalar(R / 60 * (flat || now.kind === 4 ? 1 : 0.4))
    }
  }
  let now = RAIN

  return {
    apply(air) {
      const s = skyAt(air), still = air.still || air.low
      key.color.copy(lit(s.key))
      key.position.set(...s.toward).normalize().multiplyScalar(R * 3)
      key.castShadow = !air.low
      fill.color.copy(lit(s.above))
      fill.groundColor.copy(lit(s.below))
      beat = 0
      if (!sky || !fall) {                                      // a room: the light of the day comes in, softer, and the lamps do the rest
        key.position.set(s.toward[0] * 0.6 + 0.25, 1.25, 0.95).normalize().multiplyScalar(R * 3)
        key.intensity = s.power * 0.8
        fill.intensity = s.fill * (air.theme === 'dark' ? 1.3 : 1.2)
        world.background = lit(mix(air.theme === 'dark' ? [19, 31, 38] : [223, 230, 228], s.bands[2], 0.07))
        world.fog = null
        return
      }
      key.intensity = s.power
      fill.intensity = s.fill
      const u = (sky.material as any).uniforms, v = (fall.material as any).uniforms, haze = mix(s.bands[3], s.bands[4], 0.5)
      s.bands.forEach((c, i) => u.bands.value[i].copy(paint(c)))
      u.night.value = s.night
      u.toward.value.set(...s.toward)
      u.disc.value.copy(s.night > 0.5 ? plain(0xf1ead6) : paint(mix(s.key, [255, 255, 255], 0.45)))
      u.cloud.value.copy(paint(mix(s.bands[4], s.night > 0.5 ? s.bands[2] : [250, 250, 247], s.night > 0.5 ? 0.4 : air.weather === 'rain' ? 0.12 : 0.55)))
      u.cover.value.set(...({ clear: [0.3, 0.75], cloudy: [0.72, 0.9], rain: [0.8, 0.8], snow: [0.8, 0.55], fog: [1, 0] } as Record<Weather, [number, number]>)[air.weather])
      if (air.low) u.cover.value.y = 0
      world.background = lit(s.bands[2])
      ;(world.fog as any).color.copy(lit(haze));
      [thin, thick] = ({ clear: [0.1, 9], cloudy: [0, 6.5], rain: [-0.6, 4.2], snow: [-0.6, 3.6], fog: [-0.95, 1.75] } as Record<Weather, [number, number]>)[air.weather]

      const falling = air.weather === 'rain' ? RAIN : air.weather === 'snow' ? SNOW : air.weather === 'fog' ? MIST
        : air.season === 'spring' ? PETALS : air.season === 'autumn' ? LEAVES : air.season === 'summer' && s.night > 0.5 ? FIREFLIES : null
      fall.visible = !!falling
      if (!falling) return
      now = falling
      fall.count = air.low ? Math.ceil(now.count / 3) : now.count
      v.kind.value = now.kind
      v.strong.value = now.strong
      const dim = now.kind === 3 ? 0 : s.night * 0.42 + (now.kind === 0 ? 0.08 : 0)      // what falls is not brighter than its hour
      v.one.value.copy(plain(now.one).lerp(paint(s.bands[1]), dim))
      v.two.value.copy(plain(now.two).lerp(paint(s.bands[1]), dim))
      if (now.kind === 4) { v.one.value.copy(paint(mix(haze, [245, 247, 247], 0.25 * (1 - s.night)))); v.two.value.copy(paint(haze)) }
      if (!still) beat = 1 / now.rate
    },
    step(seconds) {
      if (!beat) return false
      wait += Math.min(seconds, 0.25)
      const jumps = Math.floor((wait + NEAR_S) / beat)
      if (!jumps) return false
      time = (time + jumps * beat) % 3600                       // in an hour the numbers of the card would lose their detail
      wait -= jumps * beat                                      // what is left counts for the next one: they do not come later and later
      ;(sky!.material as any).uniforms.time.value = (fall!.material as any).uniforms.time.value = time
      return true
    },
    get every() { return beat },
    dispose() {
      world.remove(all)
      if (sky && fall) { for (const m of [sky, fall]) { m.geometry.dispose(); (m.material as any).dispose() } fall.dispose(); world.fog = null }
      key.shadow.map?.dispose()
    },
  }
}
