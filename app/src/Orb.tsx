import { Canvas, useFrame, useThree } from '@react-three/fiber'
import { Bloom, EffectComposer } from '@react-three/postprocessing'
import { useMemo, useRef } from 'react'
import * as THREE from 'three'

const COLORS: Record<string, string> = {
  listening: '#22d3ee', idle: '#22d3ee', thinking: '#a78bfa', speaking: '#34d399',
  starting: '#0e7490', error: '#f87171', offline: '#475569',
}
const SPEED: Record<string, number> = { thinking: 2.6, speaking: 1.8, starting: 0.4 }

function Core({ state }: { state: string }) {
  const group = useRef<THREE.Group>(null!)
  const core = useRef<THREE.Mesh>(null!)
  const rings = useRef<THREE.Group>(null!)
  const color = useMemo(() => new THREE.Color(COLORS[state] || COLORS.listening), [state])
  const target = useRef(new THREE.Color())
  const points = useMemo(() => {
    const n = 900, arr = new Float32Array(n * 3)
    for (let i = 0; i < n; i++) {
      const r = 2.2 + Math.random() * 1.6, th = Math.random() * Math.PI * 2, ph = Math.acos(2 * Math.random() - 1)
      arr.set([r * Math.sin(ph) * Math.cos(th), r * Math.sin(ph) * Math.sin(th), r * Math.cos(ph)], i * 3)
    }
    return arr
  }, [])

  const { camera, size } = useThree()
  useFrame(({ clock }, dt) => {
    const aspect = size.width / size.height
    camera.position.z += ((aspect < 1 ? 6.2 / Math.max(aspect, 0.4) : 6.2) - camera.position.z) * 0.1
    const sp = SPEED[state] ?? 1
    const t = clock.elapsedTime
    target.current.lerp(color, 0.08)
    group.current.rotation.y += dt * 0.15 * sp
    rings.current.children.forEach((r, i) => {
      r.rotation.x += dt * (0.3 + i * 0.25) * sp
      r.rotation.y += dt * (0.2 + i * 0.1) * sp
    })
    const pulse = state === 'speaking' ? 1 + Math.sin(t * 14) * 0.06 + Math.sin(t * 5.3) * 0.04
      : 1 + Math.sin(t * 1.6 * sp) * 0.04
    core.current.scale.setScalar(pulse)
    group.current.traverse((o: any) => {
      if (o.material?.color && !o.material.emissive) o.material.color.copy(target.current)
      if (o.material?.emissive) o.material.emissive.copy(target.current)
    })
  })

  return (
    <group ref={group}>
      <mesh ref={core}>
        <icosahedronGeometry args={[0.9, 3]} />
        <meshStandardMaterial emissiveIntensity={0.9} color="#000" roughness={0.3} />
      </mesh>
      <mesh>
        <icosahedronGeometry args={[1.25, 1]} />
        <meshBasicMaterial wireframe transparent opacity={0.35} />
      </mesh>
      <group ref={rings}>
        {[1.7, 2.0, 2.35].map((r, i) => (
          <mesh key={i} rotation={[i, i * 0.6, 0]}>
            <torusGeometry args={[r, 0.012, 8, 160]} />
            <meshBasicMaterial transparent opacity={0.7 - i * 0.15} />
          </mesh>
        ))}
      </group>
      <points>
        <bufferGeometry>
          <bufferAttribute attach="attributes-position" args={[points, 3]} />
        </bufferGeometry>
        <pointsMaterial size={0.018} transparent opacity={0.55} />
      </points>
    </group>
  )
}

export default function Orb({ state }: { state: string }) {
  return (
    <Canvas camera={{ position: [0, 0, 6.2], fov: 45 }} dpr={[1, 2]} gl={{ antialias: true, alpha: true }}>
      <ambientLight intensity={0.3} />
      <Core state={state} />
      <EffectComposer>
        <Bloom intensity={1.1} luminanceThreshold={0.15} mipmapBlur />
      </EffectComposer>
    </Canvas>
  )
}
