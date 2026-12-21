/**
 * Pure TypeScript parametric geometry builders & OpenUSD (.usda) / MuJoCo (.xml) / GLB (.glb) / PNG exporters.
 * Ported from scripts/r2s_kit/exporters.py.
 */

import zlib from "node:zlib";
import {
  CollisionPrim,
  JointDef,
  MaterialDef,
  MeshPart,
  PhysicsMaterialDef,
  RigidBodyDef,
  Vec3,
  sanitizePrimName,
} from "./contract.ts";

// -----------------------------------------------------------------------------
// 1. Procedural Matte PNG Generator (zero native dependencies)
// -----------------------------------------------------------------------------

function crc32(buf: Buffer): number {
  let c = 0xffffffff;
  for (let i = 0; i < buf.length; i++) {
    c ^= buf[i];
    for (let k = 0; k < 8; k++) {
      c = (c >>> 1) ^ (0xedb88320 & -(c & 1));
    }
  }
  return (c ^ 0xffffffff) >>> 0;
}

function pngChunk(tag: string, data: Buffer): Buffer {
  const lenBuf = Buffer.alloc(4);
  lenBuf.writeUInt32BE(data.length, 0);
  const tagBuf = Buffer.from(tag, "ascii");
  const crcBuf = Buffer.alloc(4);
  crcBuf.writeUInt32BE(crc32(Buffer.concat([tagBuf, data])), 0);
  return Buffer.concat([lenBuf, tagBuf, data, crcBuf]);
}

export function generateMattePng(
  baseRgb: [number, number, number] = [239, 240, 236],
  size = 128,
  seed = 42,
): Buffer {
  // Deterministic LCG noise for reproducible builds
  let state = seed >>> 0;
  const nextRand = () => {
    state = (Math.imul(1664525, state) + 1013904223) >>> 0;
    return state / 0x100000000;
  };

  const stride = 1 + size * 3;
  const raw = Buffer.alloc(size * stride);
  for (let y = 0; y < size; y++) {
    const rowOff = y * stride;
    raw[rowOff] = 0; // filter byte
    const yy = y / size;
    for (let x = 0; x < size; x++) {
      const xx = x / size;
      const noise = (nextRand() - 0.5) * 3.0;
      const wave = 1.5 * Math.sin(2.0 * Math.PI * xx * 1.5) * Math.cos(2.0 * Math.PI * yy);
      const off = rowOff + 1 + x * 3;
      raw[off] = Math.max(0, Math.min(255, Math.round(baseRgb[0] + noise + wave)));
      raw[off + 1] = Math.max(0, Math.min(255, Math.round(baseRgb[1] + noise + wave)));
      raw[off + 2] = Math.max(0, Math.min(255, Math.round(baseRgb[2] + noise + wave)));
    }
  }

  const ihdr = Buffer.alloc(13);
  ihdr.writeUInt32BE(size, 0);
  ihdr.writeUInt32BE(size, 4);
  ihdr[8] = 8; // bit depth
  ihdr[9] = 2; // RGB
  ihdr[10] = 0;
  ihdr[11] = 0;
  ihdr[12] = 0;

  const comp = zlib.deflateSync(raw, { level: 6 });
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    pngChunk("IHDR", ihdr),
    pngChunk("IDAT", comp),
    pngChunk("IEND", Buffer.alloc(0)),
  ]);
}

// -----------------------------------------------------------------------------
// 2. Right-Handed CCW Outward Primitives (Z-up)
// -----------------------------------------------------------------------------

function rotateVec3(v: Vec3, rx: number, ry: number, rz: number): Vec3 {
  let [x, y, z] = v;
  if (rx) {
    const c = Math.cos(rx), s = Math.sin(rx);
    [y, z] = [y * c - z * s, y * s + z * c];
  }
  if (ry) {
    const c = Math.cos(ry), s = Math.sin(ry);
    [x, z] = [x * c + z * s, -x * s + z * c];
  }
  if (rz) {
    const c = Math.cos(rz), s = Math.sin(rz);
    [x, y] = [x * c - y * s, x * s + y * c];
  }
  return [x, y, z];
}

export function makeBox(
  name: string,
  body: string,
  mat: string,
  sx: number,
  sy: number,
  sz: number,
  cx: number,
  cy: number,
  cz: number,
  rx = 0,
  ry = 0,
  rz = 0,
): MeshPart {
  const hx = sx * 0.5, hy = sy * 0.5, hz = sz * 0.5;
  const faces: Array<[Vec3[], Vec3]> = [
    [[[-hx, -hy, hz], [hx, -hy, hz], [hx, hy, hz], [-hx, hy, hz]], [0, 0, 1]],
    [[[-hx, hy, -hz], [hx, hy, -hz], [hx, -hy, -hz], [-hx, -hy, -hz]], [0, 0, -1]],
    [[[hx, -hy, -hz], [hx, hy, -hz], [hx, hy, hz], [hx, -hy, hz]], [1, 0, 0]],
    [[[-hx, hy, -hz], [-hx, -hy, -hz], [-hx, -hy, hz], [-hx, hy, hz]], [-1, 0, 0]],
    [[[hx, hy, -hz], [-hx, hy, -hz], [-hx, hy, hz], [hx, hy, hz]], [0, 1, 0]],
    [[[-hx, -hy, -hz], [hx, -hy, -hz], [hx, -hy, hz], [-hx, -hy, hz]], [0, -1, 0]],
  ];
  const uv4: Array<[number, number]> = [[0, 0], [1, 0], [1, 1], [0, 1]];
  const pos: number[] = [];
  const nrm: number[] = [];
  const uv: number[] = [];
  const idx: number[] = [];

  for (const [verts, n] of faces) {
    const base = pos.length / 3;
    const rn = rotateVec3(n, rx, ry, rz);
    verts.forEach((v, i) => {
      const rv = rotateVec3(v, rx, ry, rz);
      pos.push(rv[0] + cx, rv[1] + cy, rv[2] + cz);
      nrm.push(rn[0], rn[1], rn[2]);
      uv.push(uv4[i][0], uv4[i][1]);
    });
    idx.push(base, base + 1, base + 2, base, base + 2, base + 3);
  }

  return {
    name: sanitizePrimName(name),
    body,
    material: mat,
    positions: new Float32Array(pos),
    normals: new Float32Array(nrm),
    uvs: new Float32Array(uv),
    indices: new Uint32Array(idx),
  };
}

export function makeCylinder(
  name: string,
  body: string,
  mat: string,
  radius: number,
  height: number,
  cx: number,
  cy: number,
  cz: number,
  axis: "X" | "Y" | "Z" = "Z",
  segments = 20,
): MeshPart {
  const hh = height * 0.5;
  const pos: number[] = [];
  const nrm: number[] = [];
  const uv: number[] = [];
  const idx: number[] = [];

  const pushPt = (x: number, y: number, z: number, nx: number, ny: number, nz: number, u: number, v: number) => {
    let px = x, py = y, pz = z, rnx = nx, rny = ny, rnz = nz;
    if (axis === "X") {
      [px, py, pz] = [z, x, y];
      [rnx, rny, rnz] = [nz, nx, ny];
    } else if (axis === "Y") {
      [px, py, pz] = [y, z, x];
      [rnx, rny, rnz] = [ny, nz, nx];
    }
    pos.push(px + cx, py + cy, pz + cz);
    nrm.push(rnx, rny, rnz);
    uv.push(u, v);
  };

  for (let i = 0; i <= segments; i++) {
    const u = i / segments;
    const ang = 2.0 * Math.PI * u;
    const ca = Math.cos(ang), sa = Math.sin(ang);
    pushPt(radius * ca, radius * sa, -hh, ca, sa, 0, u, 0);
    pushPt(radius * ca, radius * sa, hh, ca, sa, 0, u, 1);
  }
  for (let i = 0; i < segments; i++) {
    const b0 = 2 * i;
    idx.push(b0, b0 + 2, b0 + 3, b0, b0 + 3, b0 + 1);
  }

  for (const [zv, nz, flip] of [[hh, 1, false], [-hh, -1, true]] as const) {
    const ci = pos.length / 3;
    pushPt(0, 0, zv, 0, 0, nz, 0.5, 0.5);
    const r0 = pos.length / 3;
    for (let i = 0; i < segments; i++) {
      const ang = (2.0 * Math.PI * i) / segments;
      const ca = Math.cos(ang), sa = Math.sin(ang);
      pushPt(radius * ca, radius * sa, zv, 0, 0, nz, 0.5 + 0.5 * ca, 0.5 + 0.5 * sa);
    }
    for (let i = 0; i < segments; i++) {
      const i0 = r0 + i;
      const i1 = r0 + ((i + 1) % segments);
      if (flip) idx.push(ci, i1, i0);
      else idx.push(ci, i0, i1);
    }
  }

  return {
    name: sanitizePrimName(name),
    body,
    material: mat,
    positions: new Float32Array(pos),
    normals: new Float32Array(nrm),
    uvs: new Float32Array(uv),
    indices: new Uint32Array(idx),
  };
}

// -----------------------------------------------------------------------------
// 3. Exporters: OpenUSD (.usda), MuJoCo (.xml), glTF 2.0 Binary (.glb)
// -----------------------------------------------------------------------------

export function exportUsdaString(params: {
  rootName: string;
  visuals: MeshPart[];
  collisions: CollisionPrim[];
  materials: MaterialDef[];
  physicsMaterials: PhysicsMaterialDef[];
  articulated: boolean;
  bodies?: RigidBodyDef[];
  joints?: JointDef[];
}): string {
  const root = sanitizePrimName(params.rootName);
  const bodies = params.bodies ?? [];
  const joints = params.joints ?? [];

  const lines: string[] = [
    "#usda 1.0",
    "(",
    `    defaultPrim = "${root}"`,
    "    metersPerUnit = 1",
    '    upAxis = "Z"',
    ")",
    "",
  ];

  if (params.articulated) {
    lines.push(`def Xform "${root}" (`, '    prepend apiSchemas = ["PhysicsArticulationRootAPI"]', ")", "{");
  } else {
    lines.push(`def Xform "${root}"`, "{");
  }

  // Visual Looks
  lines.push('    def Scope "Looks"', "    {");
  for (const m of params.materials) {
    const mk = sanitizePrimName(m.name);
    const [r, g, b] = m.base_color_rgb;
    const roughness = m.roughness ?? 0.55;
    const metallic = m.metallic ?? 0.0;
    lines.push(
      `        def Material "${mk}"`,
      "        {",
      `            token outputs:surface.connect = </${root}/Looks/${mk}/PreviewSurface.outputs:surface>`,
      '            def Shader "PreviewSurface"',
      "            {",
      '                uniform token info:id = "UsdPreviewSurface"',
      m.texture_rel
        ? `                color3f inputs:diffuseColor.connect = </${root}/Looks/${mk}/DiffuseTexture.outputs:rgb>`
        : `                color3f inputs:diffuseColor = (${r.toFixed(4)}, ${g.toFixed(4)}, ${b.toFixed(4)})`,
      `                float inputs:roughness = ${roughness.toFixed(3)}`,
      `                float inputs:metallic = ${metallic.toFixed(3)}`,
      "                token outputs:surface",
      "            }",
    );
    if (m.texture_rel) {
      lines.push(
        '            def Shader "StReader"',
        "            {",
        '                uniform token info:id = "UsdPrimvarReader_float2"',
        '                string inputs:varname = "st"',
        "                float2 outputs:result",
        "            }",
        '            def Shader "DiffuseTexture"',
        "            {",
        '                uniform token info:id = "UsdUVTexture"',
        `                asset inputs:file = @./${m.texture_rel}@`,
        `                float2 inputs:st.connect = </${root}/Looks/${mk}/StReader.outputs:result>`,
        '                token inputs:wrapS = "clamp"',
        '                token inputs:wrapT = "clamp"',
        "                float3 outputs:rgb",
        "            }",
      );
    }
    lines.push("        }");
  }
  lines.push("    }", "");

  // PhysicsMaterials
  lines.push('    def Scope "PhysicsMaterials"', "    {");
  for (const pm of params.physicsMaterials) {
    const pmk = sanitizePrimName(pm.name);
    lines.push(
      `        def Material "${pmk}" (`,
      '            prepend apiSchemas = ["PhysicsMaterialAPI"]',
      "        )",
      "        {",
      `            float physics:staticFriction = ${pm.static_friction.toFixed(3)}`,
      `            float physics:dynamicFriction = ${pm.dynamic_friction.toFixed(3)}`,
      `            float physics:restitution = ${(pm.restitution ?? 0.05).toFixed(3)}`,
      "        }",
    );
  }
  lines.push("    }", "");

  const fmtVec3List = (arr: Float32Array, origin: Vec3 = [0, 0, 0]) => {
    const out: string[] = [];
    for (let i = 0; i < arr.length; i += 3) {
      out.push(
        `(${(arr[i] - origin[0]).toFixed(5)}, ${(arr[i + 1] - origin[1]).toFixed(5)}, ${(arr[i + 2] - origin[2]).toFixed(5)})`,
      );
    }
    return out.join(", ");
  };

  const fmtVec2List = (arr: Float32Array) => {
    const out: string[] = [];
    for (let i = 0; i < arr.length; i += 2) {
      out.push(`(${arr[i].toFixed(4)}, ${arr[i + 1].toFixed(4)})`);
    }
    return out.join(", ");
  };

  const emitMesh = (p: MeshPart, orig: Vec3, ind: string) => {
    const tc = Math.floor(p.indices.length / 3);
    lines.push(
      `${ind}def Mesh "${sanitizePrimName(p.name)}" (`,
      `${ind}    prepend apiSchemas = ["MaterialBindingAPI"]`,
      `${ind})`,
      `${ind}{`,
      `${ind}    rel material:binding = </${root}/Looks/${sanitizePrimName(p.material)}>`,
      `${ind}    uniform token subdivisionScheme = "none"`,
      `${ind}    int[] faceVertexCounts = [${Array(tc).fill("3").join(", ")}]`,
      `${ind}    int[] faceVertexIndices = [${Array.from(p.indices).join(", ")}]`,
      `${ind}    point3f[] points = [${fmtVec3List(p.positions, orig)}]`,
      `${ind}    normal3f[] normals = [${fmtVec3List(p.normals)}] (interpolation = "vertex")`,
      `${ind}    texCoord2f[] primvars:st = [${fmtVec2List(p.uvs)}] (interpolation = "vertex")`,
      `${ind}}`,
    );
  };

  const emitCol = (c: CollisionPrim, orig: Vec3, ind: string) => {
    const px = c.pos[0] - orig[0];
    const py = c.pos[1] - orig[1];
    const pz = c.pos[2] - orig[2];
    const pmat = sanitizePrimName(c.physics_material ?? "DefaultPhys");
    const cname = sanitizePrimName(c.name);
    if (c.shape === "box") {
      const [hx, hy, hz] = c.size as [number, number, number];
      lines.push(
        `${ind}def Cube "${cname}" (`,
        `${ind}    prepend apiSchemas = ["PhysicsCollisionAPI", "MaterialBindingAPI"]`,
        `${ind})`,
        `${ind}{`,
        `${ind}    rel material:binding:physics = </${root}/PhysicsMaterials/${pmat}>`,
        `${ind}    uniform token purpose = "guide"`,
        `${ind}    double size = 1.0`,
        `${ind}    double3 xformOp:translate = (${px.toFixed(6)}, ${py.toFixed(6)}, ${pz.toFixed(6)})`,
        `${ind}    float3 xformOp:scale = (${(hx * 2).toFixed(6)}, ${(hy * 2).toFixed(6)}, ${(hz * 2).toFixed(6)})`,
        `${ind}    uniform token[] xformOpOrder = ["xformOp:translate", "xformOp:scale"]`,
        `${ind}}`,
      );
    } else {
      const [rad, hh] = c.size as [number, number];
      lines.push(
        `${ind}def Cylinder "${cname}" (`,
        `${ind}    prepend apiSchemas = ["PhysicsCollisionAPI", "MaterialBindingAPI"]`,
        `${ind})`,
        `${ind}{`,
        `${ind}    rel material:binding:physics = </${root}/PhysicsMaterials/${pmat}>`,
        `${ind}    uniform token purpose = "guide"`,
        `${ind}    uniform token axis = "${c.axis ?? "Z"}"`,
        `${ind}    double radius = ${rad.toFixed(6)}`,
        `${ind}    double height = ${(hh * 2).toFixed(6)}`,
        `${ind}    double3 xformOp:translate = (${px.toFixed(6)}, ${py.toFixed(6)}, ${pz.toFixed(6)})`,
        `${ind}    uniform token[] xformOpOrder = ["xformOp:translate"]`,
        `${ind}}`,
      );
    }
  };

  if (params.articulated) {
    for (const b of bodies) {
      const bn = sanitizePrimName(b.name);
      lines.push(
        `    def Xform "${bn}" (`,
        '        prepend apiSchemas = ["PhysicsRigidBodyAPI", "PhysicsMassAPI"]',
        "    )",
        "    {",
        `        float physics:mass = ${b.mass_kg.toFixed(3)}`,
        `        point3f physics:centerOfMass = (${b.com_local[0].toFixed(4)}, ${b.com_local[1].toFixed(4)}, ${b.com_local[2].toFixed(4)})`,
        `        float3 physics:diagonalInertia = (${b.diag_inertia[0].toFixed(5)}, ${b.diag_inertia[1].toFixed(5)}, ${b.diag_inertia[2].toFixed(5)})`,
        "        quatf physics:principalAxes = (1.0, 0.0, 0.0, 0.0)",
      );
      if (b.origin[0] !== 0 || b.origin[1] !== 0 || b.origin[2] !== 0) {
        lines.push(
          `        double3 xformOp:translate = (${b.origin[0].toFixed(6)}, ${b.origin[1].toFixed(6)}, ${b.origin[2].toFixed(6)})`,
          '        uniform token[] xformOpOrder = ["xformOp:translate"]',
        );
      }
      lines.push('        def Scope "Visuals"', "        {");
      for (const p of params.visuals) {
        if (p.body === b.name) emitMesh(p, b.origin, "            ");
      }
      lines.push("        }", '        def Scope "Collisions"', "        {");
      for (const c of params.collisions) {
        if (c.body === b.name) emitCol(c, b.origin, "            ");
      }
      lines.push("        }", "    }", "");
    }

    lines.push('    def Scope "Joints"', "    {");
    for (const j of joints) {
      const jn = sanitizePrimName(j.name);
      if (j.joint_type === "fixed") {
        lines.push(
          `        def PhysicsFixedJoint "${jn}"`,
          "        {",
          `            rel physics:body1 = </${root}/${sanitizePrimName(j.body1)}>`,
          "        }",
        );
      } else if (j.joint_type === "prismatic") {
        lines.push(
          `        def PhysicsPrismaticJoint "${jn}" (`,
          '            prepend apiSchemas = ["PhysicsDriveAPI:linear"]',
          "        )",
          "        {",
          `            rel physics:body0 = </${root}/${sanitizePrimName(j.body0 ?? "")}>`,
          `            rel physics:body1 = </${root}/${sanitizePrimName(j.body1)}>`,
          `            uniform token physics:axis = "${j.axis ?? "Z"}"`,
        );
        if (j.limits) {
          lines.push(
            `            float physics:lowerLimit = ${j.limits[0].toFixed(4)}`,
            `            float physics:upperLimit = ${j.limits[1].toFixed(4)}`,
          );
        }
        lines.push(
          '            uniform token drive:linear:physics:type = "force"',
          "            float drive:linear:physics:targetPosition = 0.0",
          `            float drive:linear:physics:stiffness = ${(j.usd_stiffness ?? 1000000).toFixed(1)}`,
          `            float drive:linear:physics:damping = ${(j.usd_damping ?? 12000).toFixed(1)}`,
          "        }",
        );
      } else if (j.joint_type === "revolute") {
        const lp0 = j.local_pos0 ?? [0, 0, 0];
        const lp1 = j.local_pos1 ?? [0, 0, 0];
        lines.push(
          `        def PhysicsRevoluteJoint "${jn}" (`,
          '            prepend apiSchemas = ["PhysicsDriveAPI:angular"]',
          "        )",
          "        {",
          `            rel physics:body0 = </${root}/${sanitizePrimName(j.body0 ?? "")}>`,
          `            rel physics:body1 = </${root}/${sanitizePrimName(j.body1)}>`,
          `            uniform token physics:axis = "${j.axis ?? "Z"}"`,
          `            point3f physics:localPos0 = (${lp0[0].toFixed(6)}, ${lp0[1].toFixed(6)}, ${lp0[2].toFixed(6)})`,
          `            point3f physics:localPos1 = (${lp1[0].toFixed(6)}, ${lp1[1].toFixed(6)}, ${lp1[2].toFixed(6)})`,
        );
        if (j.limits) {
          lines.push(
            `            float physics:lowerLimit = ${((j.limits[0] * 180) / Math.PI).toFixed(2)}`,
            `            float physics:upperLimit = ${((j.limits[1] * 180) / Math.PI).toFixed(2)}`,
          );
        }
        lines.push(
          '            uniform token drive:angular:physics:type = "force"',
          "            float drive:angular:physics:targetPosition = 0.0",
          `            float drive:angular:physics:stiffness = ${(j.usd_stiffness ?? 1000).toFixed(1)}`,
          `            float drive:angular:physics:damping = ${(j.usd_damping ?? 100).toFixed(1)}`,
          "        }",
        );
      }
    }
    lines.push("    }");
  } else {
    lines.push('    def Scope "Visuals"', "    {");
    for (const p of params.visuals) emitMesh(p, [0, 0, 0], "        ");
    lines.push("    }", '    def Scope "Collisions"', "    {");
    for (const c of params.collisions) emitCol(c, [0, 0, 0], "        ");
    lines.push("    }");
  }

  lines.push("}", "");
  return lines.join("\n");
}

export function exportMujocoXmlString(params: {
  modelName: string;
  visuals: MeshPart[];
  collisions: CollisionPrim[];
  materials: MaterialDef[];
  bodies: RigidBodyDef[];
  joints: JointDef[];
  slidingMu: number;
  articulated?: boolean;
  compliant?: boolean;
}): string {
  const articulated = params.articulated ?? true;
  const origMap = new Map(params.bodies.map((b) => [b.name, b.origin]));
  const grouped = new Map<string, { body: string; mat: string; parts: MeshPart[] }>();
  for (const p of params.visuals) {
    const k = `${p.body}::${p.material}`;
    const g = grouped.get(k) ?? { body: p.body, mat: p.material, parts: [] };
    g.parts.push(p);
    grouped.set(k, g);
  }
  const meshEntries = [...grouped.values()]
    .sort((a, b) => a.body.localeCompare(b.body) || a.mat.localeCompare(b.mat))
    .map((g) => {
      const mn = sanitizePrimName(`${g.body}_${g.mat}`);
      return { mn, rel: `meshes/${mn}.stl`, bn: g.body, mat: g.mat };
    });

  const quat: Record<string, string> = {
    X: "0.7071068 0 0.7071068 0",
    Y: "0.7071068 -0.7071068 0 0",
    Z: "1 0 0 0",
  };
  const axisVec: Record<string, string> = { X: "1 0 0", Y: "0 1 0", Z: "0 0 1" };
  const jointByBody1 = new Map(
    params.joints.filter((j) => j.joint_type === "prismatic" || j.joint_type === "revolute").map((j) => [j.body1, j]),
  );
  const children = new Map<string | null, RigidBodyDef[]>();
  for (const b of params.bodies) {
    const key = b.parent ?? null;
    const arr = children.get(key) ?? [];
    arr.push(b);
    children.set(key, arr);
  }

  const solAttrs = params.compliant ? ' solref="0.025 1.0" solimp="0.88 0.96 0.003"' : "";
  const lines: string[] = [
    `<mujoco model="${sanitizePrimName(params.modelName)}">`,
    '  <compiler angle="radian" autolimits="true" meshdir="."/>',
    '  <option timestep="0.002" gravity="0 0 -9.81" integrator="implicitfast"/>',
    "  <default>",
    '    <default class="vis"><geom contype="0" conaffinity="0" group="0" mass="0"/></default>',
    `    <default class="col"><geom contype="1" conaffinity="1" group="3" mass="0" friction="${params.slidingMu.toFixed(3)} 0.005 0.0001"${solAttrs} rgba="0.15 0.78 0.28 0.30"/></default>`,
    "  </default>",
    "  <asset>",
  ];

  for (const m of params.materials) {
    const [r, g, b] = m.base_color_rgb;
    const rough = m.roughness ?? 0.55;
    lines.push(
      `    <material name="${sanitizePrimName(m.name)}" rgba="${r.toFixed(3)} ${g.toFixed(3)} ${b.toFixed(3)} 1" specular="${Math.max(0.15, 1.0 - rough).toFixed(2)}" shininess="0.4"/>`,
    );
  }
  for (const e of meshEntries) {
    lines.push(`    <mesh name="${e.mn}" file="${e.rel}" inertia="shell"/>`);
  }
  lines.push("  </asset>", "  <worldbody>");

  const emitCols = (bn: string, orig: Vec3, ind: string) => {
    for (const c of params.collisions) {
      if (c.body !== bn) continue;
      const px = c.pos[0] - orig[0], py = c.pos[1] - orig[1], pz = c.pos[2] - orig[2];
      if (c.shape === "box") {
        const [hx, hy, hz] = c.size as [number, number, number];
        lines.push(
          `${ind}<geom name="${sanitizePrimName(c.name)}" class="col" type="box" pos="${px.toFixed(6)} ${py.toFixed(6)} ${pz.toFixed(6)}" size="${hx.toFixed(6)} ${hy.toFixed(6)} ${hz.toFixed(6)}"/>`,
        );
      } else {
        const [rad, hh] = c.size as [number, number];
        lines.push(
          `${ind}<geom name="${sanitizePrimName(c.name)}" class="col" type="cylinder" pos="${px.toFixed(6)} ${py.toFixed(6)} ${pz.toFixed(6)}" quat="${quat[c.axis ?? "Z"]}" size="${rad.toFixed(6)} ${hh.toFixed(6)}"/>`,
        );
      }
    }
  };

  if (articulated) {
    const emitBody = (b: RigidBodyDef, parentOrig: Vec3, depth: number) => {
      const ind = "  ".repeat(depth);
      const rx = b.origin[0] - parentOrig[0];
      const ry = b.origin[1] - parentOrig[1];
      const rz = b.origin[2] - parentOrig[2];
      lines.push(`${ind}<body name="${sanitizePrimName(b.name)}" pos="${rx.toFixed(6)} ${ry.toFixed(6)} ${rz.toFixed(6)}">`);
      lines.push(
        `${ind}  <inertial pos="${b.com_local[0].toFixed(4)} ${b.com_local[1].toFixed(4)} ${b.com_local[2].toFixed(4)}" mass="${b.mass_kg.toFixed(3)}" diaginertia="${b.diag_inertia[0].toFixed(5)} ${b.diag_inertia[1].toFixed(5)} ${b.diag_inertia[2].toFixed(5)}"/>`,
      );
      const j = jointByBody1.get(b.name);
      if (j) {
        const jtype = j.joint_type === "prismatic" ? "slide" : "hinge";
        const lim = j.limits ? `limited="true" range="${j.limits[0].toFixed(4)} ${j.limits[1].toFixed(4)}"` : "";
        lines.push(
          `${ind}  <joint name="${sanitizePrimName(j.name)}" type="${jtype}" axis="${axisVec[j.axis ?? "Z"]}" ${lim} damping="${j.mj_damping ?? 60}" armature="${j.mj_armature ?? 0.5}" frictionloss="${j.mj_frictionloss ?? 5}" solreffriction="0.004 1" solimpfriction="0.995 0.999 0.001"/>`,
        );
      }
      for (const e of meshEntries) {
        if (e.bn === b.name) {
          lines.push(`${ind}  <geom name="vis_${e.mn}" class="vis" type="mesh" mesh="${e.mn}" material="${sanitizePrimName(e.mat)}"/>`);
        }
      }
      emitCols(b.name, b.origin, ind + "  ");
      for (const ch of children.get(b.name) ?? []) emitBody(ch, b.origin, depth + 1);
      lines.push(`${ind}</body>`);
    };

    for (const rootB of children.get(null) ?? []) emitBody(rootB, [0, 0, 0], 2);
    lines.push("  </worldbody>");
    if (params.bodies.length > 1) {
      lines.push("  <contact>");
      for (let i = 0; i < params.bodies.length; i++) {
        for (let k = i + 1; k < params.bodies.length; k++) {
          lines.push(`    <exclude body1="${sanitizePrimName(params.bodies[i].name)}" body2="${sanitizePrimName(params.bodies[k].name)}"/>`);
        }
      }
      lines.push("  </contact>");
    }
  } else {
    const totM = params.bodies.reduce((s, b) => s + b.mass_kg, 0) || 10.0;
    lines.push(`    <body name="static_root" pos="0 0 0"><inertial pos="0 0 0.4" mass="${totM.toFixed(3)}" diaginertia="1 1 1"/>`);
    for (const e of meshEntries) {
      const [ox, oy, oz] = origMap.get(e.bn) ?? [0, 0, 0];
      lines.push(`      <geom name="vis_${e.mn}" class="vis" type="mesh" mesh="${e.mn}" material="${sanitizePrimName(e.mat)}" pos="${ox.toFixed(6)} ${oy.toFixed(6)} ${oz.toFixed(6)}"/>`);
    }
    for (const b of params.bodies) emitCols(b.name, [0, 0, 0], "      ");
    lines.push("    </body>", "  </worldbody>");
  }

  lines.push("</mujoco>", "");
  return lines.join("\n");
}

export function exportGlbBuffer(
  visuals: MeshPart[],
  materials: MaterialDef[],
  pngByMat: Record<string, Buffer> = {},
): Buffer {
  const matIdx = new Map(materials.map((m, i) => [m.name, i]));
  const chunks: Buffer[] = [];
  let binLen = 0;
  const bvs: Array<Record<string, unknown>> = [];
  const accs: Array<Record<string, unknown>> = [];
  const imgs: Array<Record<string, unknown>> = [];
  const texs: Array<Record<string, unknown>> = [];

  const addBv = (raw: Buffer, target?: number): number => {
    const pad = (4 - (binLen % 4)) % 4;
    if (pad > 0) {
      chunks.push(Buffer.alloc(pad));
      binLen += pad;
    }
    const off = binLen;
    chunks.push(raw);
    binLen += raw.length;
    const bv: Record<string, unknown> = { buffer: 0, byteOffset: off, byteLength: raw.length };
    if (target !== undefined) bv.target = target;
    bvs.push(bv);
    return bvs.length - 1;
  };

  const texIdxByMat = new Map<string, number>();
  for (const [mk, pb] of Object.entries(pngByMat)) {
    const iv = addBv(pb);
    imgs.push({ bufferView: iv, mimeType: "image/png", name: sanitizePrimName(mk) });
    texIdxByMat.set(mk, texs.length);
    texs.push({ sampler: 0, source: imgs.length - 1 });
  }

  const byMat = new Map<string, MeshPart[]>();
  for (const p of visuals) {
    const list = byMat.get(p.material) ?? [];
    list.push(p);
    byMat.set(p.material, list);
  }

  const prims: Array<Record<string, unknown>> = [];
  for (const m of materials) {
    const parts = byMat.get(m.name) ?? [];
    if (parts.length === 0) continue;
    let totalVerts = 0;
    let totalIdx = 0;
    for (const p of parts) {
      totalVerts += p.positions.length / 3;
      totalIdx += p.indices.length;
    }
    const P = new Float32Array(totalVerts * 3);
    const N = new Float32Array(totalVerts * 3);
    const U = new Float32Array(totalVerts * 2);
    const I = new Uint32Array(totalIdx);
    const minP = [Infinity, Infinity, Infinity];
    const maxP = [-Infinity, -Infinity, -Infinity];

    let vOff = 0;
    let iOff = 0;
    for (const p of parts) {
      const nv = p.positions.length / 3;
      for (let i = 0; i < nv; i++) {
        // Z-up (x, y, z) -> Y-up glTF (x, z, -y)
        const gx = p.positions[i * 3];
        const gy = p.positions[i * 3 + 2];
        const gz = -p.positions[i * 3 + 1];
        const base3 = (vOff + i) * 3;
        P[base3] = gx; P[base3 + 1] = gy; P[base3 + 2] = gz;
        if (gx < minP[0]) minP[0] = gx; if (gx > maxP[0]) maxP[0] = gx;
        if (gy < minP[1]) minP[1] = gy; if (gy > maxP[1]) maxP[1] = gy;
        if (gz < minP[2]) minP[2] = gz; if (gz > maxP[2]) maxP[2] = gz;

        N[base3] = p.normals[i * 3];
        N[base3 + 1] = p.normals[i * 3 + 2];
        N[base3 + 2] = -p.normals[i * 3 + 1];

        U[(vOff + i) * 2] = p.uvs[i * 2];
        U[(vOff + i) * 2 + 1] = p.uvs[i * 2 + 1];
      }
      for (let k = 0; k < p.indices.length; k++) {
        I[iOff + k] = p.indices[k] + vOff;
      }
      vOff += nv;
      iOff += p.indices.length;
    }

    const ap = accs.length;
    accs.push({
      bufferView: addBv(Buffer.from(P.buffer, P.byteOffset, P.byteLength), 34962),
      componentType: 5126,
      count: totalVerts,
      type: "VEC3",
      min: minP,
      max: maxP,
    });
    const an = accs.length;
    accs.push({
      bufferView: addBv(Buffer.from(N.buffer, N.byteOffset, N.byteLength), 34962),
      componentType: 5126,
      count: totalVerts,
      type: "VEC3",
    });
    const au = accs.length;
    accs.push({
      bufferView: addBv(Buffer.from(U.buffer, U.byteOffset, U.byteLength), 34962),
      componentType: 5126,
      count: totalVerts,
      type: "VEC2",
    });
    const ai = accs.length;
    accs.push({
      bufferView: addBv(Buffer.from(I.buffer, I.byteOffset, I.byteLength), 34963),
      componentType: 5125,
      count: totalIdx,
      type: "SCALAR",
    });
    prims.push({
      attributes: { POSITION: ap, NORMAL: an, TEXCOORD_0: au },
      indices: ai,
      material: matIdx.get(m.name),
    });
  }

  const gltfMats = materials.map((m) => {
    const pbr: Record<string, unknown> = {
      metallicFactor: m.metallic ?? 0.0,
      roughnessFactor: m.roughness ?? 0.55,
    };
    const ti = texIdxByMat.get(m.name);
    if (ti !== undefined) {
      pbr.baseColorTexture = { index: ti };
      pbr.baseColorFactor = [1.0, 1.0, 1.0, 1.0];
    } else {
      pbr.baseColorFactor = [...m.base_color_rgb, 1.0];
    }
    return { name: m.name, pbrMetallicRoughness: pbr };
  });

  const binPad = (4 - (binLen % 4)) % 4;
  if (binPad > 0) {
    chunks.push(Buffer.alloc(binPad));
    binLen += binPad;
  }
  const binBuf = Buffer.concat(chunks);

  const gltf: Record<string, unknown> = {
    asset: { version: "2.0", generator: "r2s_kit.exporters.ts" },
    scene: 0,
    scenes: [{ nodes: [0] }],
    nodes: [{ name: "AssetRoot", mesh: 0 }],
    meshes: [{ name: "AssetMesh", primitives: prims }],
    materials: gltfMats,
    buffers: [{ byteLength: binBuf.length }],
    bufferViews: bvs,
    accessors: accs,
  };
  if (imgs.length > 0) {
    gltf.images = imgs;
    gltf.textures = texs;
    gltf.samplers = [{ magFilter: 9729, minFilter: 9987, wrapS: 33071, wrapT: 33071 }];
  }

  let jsonBuf = Buffer.from(JSON.stringify(gltf), "utf-8");
  const jsonPad = (4 - (jsonBuf.length % 4)) % 4;
  if (jsonPad > 0) {
    jsonBuf = Buffer.concat([jsonBuf, Buffer.alloc(jsonPad, 0x20)]);
  }

  const totalLen = 12 + 8 + jsonBuf.length + 8 + binBuf.length;
  const header = Buffer.alloc(12);
  header.writeUInt32LE(0x46546c67, 0);
  header.writeUInt32LE(2, 4);
  header.writeUInt32LE(totalLen, 8);

  const jHead = Buffer.alloc(8);
  jHead.writeUInt32LE(jsonBuf.length, 0);
  jHead.writeUInt32LE(0x4e4f534a, 4);

  const bHead = Buffer.alloc(8);
  bHead.writeUInt32LE(binBuf.length, 0);
  bHead.writeUInt32LE(0x004e4942, 4);

  return Buffer.concat([header, jHead, jsonBuf, bHead, binBuf]);
}

// -----------------------------------------------------------------------------
// 4. Parametric Preset Builders for Interactive Workbench & Self-Test
// -----------------------------------------------------------------------------

export interface ParametricExportConfig {
  preset: "mini_desk" | "cardboard_box" | "fabric_frame_box" | "roll_cage";
  lengthX: number;
  depthY: number;
  heightZ: number;
  massKg: number;
  slidingMu: number;
  usdStiffness?: number;
  articulated?: boolean;
}

export function buildPresetAsset(cfg: ParametricExportConfig) {
  const lx = Math.max(0.1, cfg.lengthX);
  const dy = Math.max(0.1, cfg.depthY);
  const hz = Math.max(0.1, cfg.heightZ);
  const mass = Math.max(0.1, cfg.massKg);
  const mu = Math.max(0.05, Math.min(2.0, cfg.slidingMu));
  const stiff = cfg.usdStiffness ?? 1_000_000.0;

  if (cfg.preset === "mini_desk") {
    const articulated = cfg.articulated ?? true;
    const topThick = 0.022;
    const legH = Math.max(0.2, hz - topThick);
    const legX = Math.max(0.08, lx * 0.42);
    const upperMass = Number((mass * 0.615).toFixed(2));
    const baseMass = Number((mass - upperMass).toFixed(2));
    const png = generateMattePng([239, 240, 236], 64);

    const materials: MaterialDef[] = [
      { name: "top_mat", base_color_rgb: [0.93, 0.93, 0.92], roughness: 0.45, metallic: 0.0, texture_rel: "textures/top.png" },
      { name: "steel_mat", base_color_rgb: [0.22, 0.24, 0.27], roughness: 0.4, metallic: 0.35 },
    ];
    const physicsMaterials: PhysicsMaterialDef[] = [
      { name: "TopPhys", static_friction: mu, dynamic_friction: mu, restitution: 0.05 },
    ];
    const visuals: MeshPart[] = [
      makeBox("leg_left", "base_assembly", "steel_mat", 0.06, 0.06, legH * 0.72, -legX, 0, legH * 0.36),
      makeBox("leg_right", "base_assembly", "steel_mat", 0.06, 0.06, legH * 0.72, legX, 0, legH * 0.36),
      makeBox("foot_left", "base_assembly", "steel_mat", 0.07, dy * 0.92, 0.03, -legX, 0, 0.015),
      makeBox("foot_right", "base_assembly", "steel_mat", 0.07, dy * 0.92, 0.03, legX, 0, 0.015),
      makeBox("crossbar", "base_assembly", "steel_mat", legX * 2, 0.04, 0.04, 0, 0, legH * 0.28),
      makeBox("upper_leg_l", "lift_assembly", "steel_mat", 0.048, 0.048, legH * 0.55, -legX, 0, hz - topThick - legH * 0.275),
      makeBox("upper_leg_r", "lift_assembly", "steel_mat", 0.048, 0.048, legH * 0.55, legX, 0, hz - topThick - legH * 0.275),
      makeBox("top_board", "lift_assembly", "top_mat", lx, dy, topThick, 0, 0, hz - topThick * 0.5),
    ];
    const collisions: CollisionPrim[] = [
      { name: "col_foot_l", body: "base_assembly", shape: "box", pos: [-legX, 0, 0.015], size: [0.035, dy * 0.46, 0.015], physics_material: "TopPhys" },
      { name: "col_foot_r", body: "base_assembly", shape: "box", pos: [legX, 0, 0.015], size: [0.035, dy * 0.46, 0.015], physics_material: "TopPhys" },
      { name: "col_leg_l", body: "base_assembly", shape: "box", pos: [-legX, 0, legH * 0.36], size: [0.03, 0.03, legH * 0.36], physics_material: "TopPhys" },
      { name: "col_leg_r", body: "base_assembly", shape: "box", pos: [legX, 0, legH * 0.36], size: [0.03, 0.03, legH * 0.36], physics_material: "TopPhys" },
      { name: "col_top", body: "lift_assembly", shape: "box", pos: [0, 0, hz - topThick * 0.5], size: [lx * 0.5, dy * 0.5, topThick * 0.5], physics_material: "TopPhys" },
    ];
    const bodies: RigidBodyDef[] = [
      { name: "base_assembly", origin: [0, 0, 0], mass_kg: baseMass, com_local: [0, 0, legH * 0.3], diag_inertia: [0.5, 0.5, 0.5], parent: null },
      { name: "lift_assembly", origin: [0, 0, 0], mass_kg: upperMass, com_local: [0, 0, hz - 0.08], diag_inertia: [0.8, 2.0, 2.0], parent: "base_assembly" },
    ];
    const joints: JointDef[] = [
      { name: "base_fix", joint_type: "fixed", body0: null, body1: "base_assembly" },
      { name: "lift_slide", joint_type: "prismatic", body0: "base_assembly", body1: "lift_assembly", axis: "Z", limits: [-0.18, 0.27], usd_stiffness: stiff, usd_damping: 12000.0 },
    ];
    const spec = {
      schema_version: "1.0",
      asset_id: "mini-desk-001",
      version: "v0.1",
      creation_mode: "field_measured",
      source_class: "real",
      dimensions: { overall: { length_x_m: { value: lx, source: "measured" }, depth_y_m: { value: dy, source: "measured" }, height_z_m: { value: hz, source: "measured" } } },
      mass_inertia: { mass_kg: { value: mass, source: "estimated" }, body_masses_kg: { base_assembly: baseMass, lift_assembly: upperMass } },
      friction: { sliding_mu: { value: mu, source: "assumed" } },
    };
    const usda = exportUsdaString({ rootName: "MiniDesk", visuals, collisions, materials, physicsMaterials, articulated, bodies, joints });
    const mjcf = exportMujocoXmlString({ modelName: "mini_desk", visuals, collisions, materials, bodies, joints, slidingMu: mu, articulated });
    const glb = exportGlbBuffer(visuals, materials, { top_mat: png });
    return { assetId: "mini-desk-001", rootName: "MiniDesk", spec, usda, mjcf, glb, png, visualsCount: visuals.length, collisionsCount: collisions.length };
  }

  if (cfg.preset === "roll_cage") {
    const postR = 0.016;
    const baseH = 0.14;
    const materials: MaterialDef[] = [
      { name: "galv_steel", base_color_rgb: [0.68, 0.71, 0.74], roughness: 0.38, metallic: 0.65 },
      { name: "caster_rubber", base_color_rgb: [0.16, 0.17, 0.19], roughness: 0.78, metallic: 0.0 },
    ];
    const physicsMaterials: PhysicsMaterialDef[] = [
      { name: "SteelPhys", static_friction: mu, dynamic_friction: mu, restitution: 0.05 },
    ];
    const visuals: MeshPart[] = [
      makeBox("deck_plate", "cage_root", "galv_steel", lx, dy, 0.03, 0, 0, baseH),
      makeCylinder("post_fl", "cage_root", "galv_steel", postR, hz - baseH, -lx * 0.47, -dy * 0.47, baseH + (hz - baseH) * 0.5, "Z", 12),
      makeCylinder("post_fr", "cage_root", "galv_steel", postR, hz - baseH, lx * 0.47, -dy * 0.47, baseH + (hz - baseH) * 0.5, "Z", 12),
      makeCylinder("post_bl", "cage_root", "galv_steel", postR, hz - baseH, -lx * 0.47, dy * 0.47, baseH + (hz - baseH) * 0.5, "Z", 12),
      makeCylinder("post_br", "cage_root", "galv_steel", postR, hz - baseH, lx * 0.47, dy * 0.47, baseH + (hz - baseH) * 0.5, "Z", 12),
      makeBox("side_wall_l", "cage_root", "galv_steel", 0.02, dy * 0.94, hz - baseH, -lx * 0.47, 0, baseH + (hz - baseH) * 0.5),
      makeBox("side_wall_r", "cage_root", "galv_steel", 0.02, dy * 0.94, hz - baseH, lx * 0.47, 0, baseH + (hz - baseH) * 0.5),
      makeCylinder("caster_fl", "cage_root", "caster_rubber", 0.06, 0.04, -lx * 0.4, -dy * 0.4, 0.06, "X", 14),
      makeCylinder("caster_fr", "cage_root", "caster_rubber", 0.06, 0.04, lx * 0.4, -dy * 0.4, 0.06, "X", 14),
      makeCylinder("caster_bl", "cage_root", "caster_rubber", 0.06, 0.04, -lx * 0.4, dy * 0.4, 0.06, "X", 14),
      makeCylinder("caster_br", "cage_root", "caster_rubber", 0.06, 0.04, lx * 0.4, dy * 0.4, 0.06, "X", 14),
    ];
    const collisions: CollisionPrim[] = [
      { name: "col_deck", body: "cage_root", shape: "box", pos: [0, 0, baseH], size: [lx * 0.5, dy * 0.5, 0.015], physics_material: "SteelPhys" },
      { name: "col_wall_l", body: "cage_root", shape: "box", pos: [-lx * 0.47, 0, baseH + (hz - baseH) * 0.5], size: [0.015, dy * 0.47, (hz - baseH) * 0.5], physics_material: "SteelPhys" },
      { name: "col_wall_r", body: "cage_root", shape: "box", pos: [lx * 0.47, 0, baseH + (hz - baseH) * 0.5], size: [0.015, dy * 0.47, (hz - baseH) * 0.5], physics_material: "SteelPhys" },
      { name: "col_caster_fl", body: "cage_root", shape: "cylinder", pos: [-lx * 0.4, -dy * 0.4, 0.06], size: [0.06, 0.02], axis: "X", physics_material: "SteelPhys" },
      { name: "col_caster_fr", body: "cage_root", shape: "cylinder", pos: [lx * 0.4, -dy * 0.4, 0.06], size: [0.06, 0.02], axis: "X", physics_material: "SteelPhys" },
      { name: "col_caster_bl", body: "cage_root", shape: "cylinder", pos: [-lx * 0.4, dy * 0.4, 0.06], size: [0.06, 0.02], axis: "X", physics_material: "SteelPhys" },
      { name: "col_caster_br", body: "cage_root", shape: "cylinder", pos: [lx * 0.4, dy * 0.4, 0.06], size: [0.06, 0.02], axis: "X", physics_material: "SteelPhys" },
    ];
    const bodies: RigidBodyDef[] = [
      { name: "cage_root", origin: [0, 0, 0], mass_kg: mass, com_local: [0, 0, hz * 0.42], diag_inertia: [6.2, 5.4, 4.1], parent: null },
    ];
    const spec = {
      schema_version: "1.0",
      asset_id: "roll-cage-001",
      version: "v0.4",
      creation_mode: "field_measured",
      source_class: "real",
      dimensions: { overall: { length_x_m: { value: lx, source: "measured" }, depth_y_m: { value: dy, source: "measured" }, height_z_m: { value: hz, source: "measured" } } },
      mass_inertia: { mass_kg: { value: mass, source: "assumed" } },
      friction: { sliding_mu: { value: mu, source: "assumed" } },
    };
    const usda = exportUsdaString({ rootName: "RollCage", visuals, collisions, materials, physicsMaterials, articulated: false, bodies });
    const mjcf = exportMujocoXmlString({ modelName: "roll_cage", visuals, collisions, materials, bodies, joints: [], slidingMu: mu, articulated: false });
    const glb = exportGlbBuffer(visuals, materials);
    return { assetId: "roll-cage-001", rootName: "RollCage", spec, usda, mjcf, glb, png: null, visualsCount: visuals.length, collisionsCount: collisions.length };
  }

  // cardboard_box or fabric_frame_box
  const isFabric = cfg.preset === "fabric_frame_box";
  const baseColor: Vec3 = isFabric ? [0.24, 0.34, 0.46] : [0.69, 0.54, 0.37];
  const png = generateMattePng(isFabric ? [62, 88, 118] : [178, 140, 96], 64);
  const materials: MaterialDef[] = [
    { name: isFabric ? "fabric_mat" : "kraft_mat", base_color_rgb: baseColor, roughness: isFabric ? 0.88 : 0.78, metallic: 0.0, texture_rel: "textures/surface.png" },
  ];
  const physicsMaterials: PhysicsMaterialDef[] = [
    { name: "BoxPhys", static_friction: mu, dynamic_friction: mu, restitution: 0.02 },
  ];
  const visuals: MeshPart[] = [
    makeBox("box_shell", "prop_body", materials[0].name, lx, dy, hz, 0, 0, hz * 0.5),
  ];
  const collisions: CollisionPrim[] = [
    { name: "col_box", body: "prop_body", shape: "box", pos: [0, 0, hz * 0.5], size: [lx * 0.5, dy * 0.5, hz * 0.5], physics_material: "BoxPhys" },
  ];
  const ix = (mass * (dy * dy + hz * hz)) / 12;
  const iy = (mass * (lx * lx + hz * hz)) / 12;
  const iz = (mass * (lx * lx + dy * dy)) / 12;
  const bodies: RigidBodyDef[] = [
    { name: "prop_body", origin: [0, 0, 0], mass_kg: mass, com_local: [0, 0, hz * 0.5], diag_inertia: [ix, iy, iz], parent: null },
  ];
  const assetId = isFabric ? "fabric-frame-box-001" : "cardboard-box-001";
  const rootName = isFabric ? "FabricFrameBox" : "CardboardBox";
  const spec = {
    schema_version: "1.0",
    asset_id: assetId,
    version: isFabric ? "v0.1" : "v0.2",
    creation_mode: isFabric ? "blind_video_inference" : "field_measured",
    source_class: "real",
    dimensions: { overall: { length_x_m: { value: lx, source: isFabric ? "estimated" : "measured" }, depth_y_m: { value: dy, source: isFabric ? "estimated" : "measured" }, height_z_m: { value: hz, source: isFabric ? "estimated" : "measured" } } },
    mass_inertia: { mass_kg: { value: mass, source: isFabric ? "estimated" : "measured" }, inertia_kg_m2: { value: [ix, iy, iz], source: "estimated" } },
    friction: { sliding_mu: { value: mu, source: "assumed" } },
  };
  const usda = exportUsdaString({ rootName, visuals, collisions, materials, physicsMaterials, articulated: false, bodies });
  const mjcf = exportMujocoXmlString({ modelName: assetId.replace(/-/g, "_"), visuals, collisions, materials, bodies, joints: [], slidingMu: mu, articulated: false, compliant: isFabric });
  const glb = exportGlbBuffer(visuals, materials, { [materials[0].name]: png });
  return { assetId, rootName, spec, usda, mjcf, glb, png, visualsCount: visuals.length, collisionsCount: collisions.length };
}
