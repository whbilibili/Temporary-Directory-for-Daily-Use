const fs = require("fs");

const [inputPath, outputPath] = process.argv.slice(2);
if (!inputPath || !outputPath) {
  throw new Error("Usage: node generate_qinggan_route_overlay.js <osrm.json> <overlay.svgfrag>");
}

const response = JSON.parse(fs.readFileSync(inputPath, "utf8"));
if (response.code !== "Ok" || !response.routes?.[0]?.geometry?.coordinates) {
  throw new Error(`OSRM route unavailable: ${response.code || "unknown"}`);
}

const route = response.routes[0];
const coordinates = route.geometry.coordinates;

// Geographic waypoints and their chosen positions on the oblique 3D terrain board.
// The mapping keeps the actual road shape while warping it gently into the artwork.
const controls = [
  { source: [101.778, 36.617], target: [2300, 1536] }, // Xining
  { source: [101.570, 36.486], target: [2173, 1642] }, // Ta'er Monastery
  { source: [100.990, 36.440], target: [1954, 1554] }, // Riyue Mountain
  { source: [100.460, 36.590], target: [1844, 1466] }, // Erlangjian
  { source: [99.080, 36.780], target: [769, 1343] },   // Chaka
  { source: [97.370, 37.370], target: [678, 1114] },   // Delingha
  { source: [95.360, 37.850], target: [459, 903] },    // Dachaidan
  { source: [94.340, 39.630], target: [733, 552] },    // Aksai
  { source: [94.660, 40.140], target: [824, 428] },    // Dunhuang
  { source: [95.780, 40.520], target: [1160, 360] },   // Guazhou
  { source: [98.290, 39.770], target: [1425, 393] },   // Jiayuguan
  { source: [100.450, 38.930], target: [1754, 464] },  // Zhangye
  { source: [100.940, 38.190], target: [2045, 780] },  // Biandukou
  { source: [101.620, 37.380], target: [2446, 1114] }, // Menyuan
  { source: [101.778, 36.617], target: [2300, 1536] }, // Xining return
];

function baseProject([lon, lat]) {
  return [
    250 + (lon - 94.0) * 270,
    310 + (40.7 - lat) * 305,
  ];
}

const controlDisplacements = controls.map((control) => {
  const [baseX, baseY] = baseProject(control.source);
  return {
    ...control,
    displacement: [
      control.target[0] - baseX,
      control.target[1] - baseY,
    ],
  };
});

function warp(point) {
  const [baseX, baseY] = baseProject(point);
  const nearest = controlDisplacements
    .map((control) => {
      const dx = (point[0] - control.source[0]) * 0.79;
      const dy = point[1] - control.source[1];
      return { control, distance: Math.hypot(dx, dy) };
    })
    .sort((a, b) => a.distance - b.distance)
    .slice(0, 4);

  if (nearest[0].distance < 0.0005) {
    return nearest[0].control.target;
  }

  let weightTotal = 0;
  let displacementX = 0;
  let displacementY = 0;
  for (const item of nearest) {
    const weight = 1 / Math.pow(item.distance + 0.025, 2.4);
    weightTotal += weight;
    displacementX += item.control.displacement[0] * weight;
    displacementY += item.control.displacement[1] * weight;
  }

  return [
    baseX + displacementX / weightTotal,
    baseY + displacementY / weightTotal,
  ];
}

function pointSegmentDistance(point, start, end) {
  const dx = end[0] - start[0];
  const dy = end[1] - start[1];
  if (dx === 0 && dy === 0) return Math.hypot(point[0] - start[0], point[1] - start[1]);
  const t = Math.max(0, Math.min(1, ((point[0] - start[0]) * dx + (point[1] - start[1]) * dy) / (dx * dx + dy * dy)));
  const projected = [start[0] + t * dx, start[1] + t * dy];
  return Math.hypot(point[0] - projected[0], point[1] - projected[1]);
}

function simplify(points, tolerance = 2.8) {
  if (points.length <= 2) return points;
  let maxDistance = 0;
  let splitIndex = 0;
  for (let index = 1; index < points.length - 1; index += 1) {
    const distance = pointSegmentDistance(points[index], points[0], points[points.length - 1]);
    if (distance > maxDistance) {
      maxDistance = distance;
      splitIndex = index;
    }
  }
  if (maxDistance <= tolerance) return [points[0], points[points.length - 1]];
  const left = simplify(points.slice(0, splitIndex + 1), tolerance);
  const right = simplify(points.slice(splitIndex), tolerance);
  return left.slice(0, -1).concat(right);
}

function nearestIndex(source, startIndex, endIndex) {
  let bestIndex = startIndex;
  let bestDistance = Infinity;
  for (let index = startIndex; index <= endIndex; index += 1) {
    const point = coordinates[index];
    const dx = (point[0] - source[0]) * 0.79;
    const dy = point[1] - source[1];
    const distance = dx * dx + dy * dy;
    if (distance < bestDistance) {
      bestDistance = distance;
      bestIndex = index;
    }
  }
  return bestIndex;
}

const waypointIndices = [0];
for (let controlIndex = 1; controlIndex < controls.length - 1; controlIndex += 1) {
  const remaining = controls.length - controlIndex - 1;
  const start = waypointIndices[waypointIndices.length - 1] + 1;
  const end = coordinates.length - remaining - 1;
  waypointIndices.push(nearestIndex(controls[controlIndex].source, start, end));
}
waypointIndices.push(coordinates.length - 1);

const warped = coordinates.map(warp);

function pathData(points) {
  const simplified = simplify(points);
  return simplified
    .map(([x, y], index) => `${index === 0 ? "M" : "L"}${x.toFixed(1)} ${y.toFixed(1)}`)
    .join(" ");
}

const fullPath = pathData(warped);

function legGroup(startControl, endControl) {
  const startIndex = waypointIndices[startControl];
  const endIndex = waypointIndices[endControl];
  return pathData(warped.slice(startIndex, endIndex + 1));
}

const daySegments = [
  { day: "D2", path: legGroup(0, 4) },
  { day: "D3", path: legGroup(4, 5) },
  { day: "D4", path: legGroup(5, 6) },
  { day: "D5", path: legGroup(6, 8) },
  { day: "D7", path: legGroup(8, 10) },
  { day: "D8", path: legGroup(10, 11) },
  { day: "D9", path: legGroup(11, 14) },
];

const overlayContent = `<!-- Generated from OpenStreetMap road data through OSRM; simplified and warped to the 3D terrain board. -->
<g id="actual-traffic-route" fill="none" stroke-linecap="round" stroke-linejoin="round">
  <path d="${fullPath}" stroke="#fff1d8" stroke-width="36" opacity="0.96"/>
  <path d="${fullPath}" stroke="#263f43" stroke-width="25"/>
  <path d="${fullPath}" stroke="#f2c66c" stroke-width="3" stroke-dasharray="16 12" opacity="0.88"/>
  <g stroke="#e04f32" stroke-width="10" marker-end="url(#routeArrow)">
${daySegments.map((segment) => `    <path data-day="${segment.day}" d="${segment.path}"/>`).join("\n")}
  </g>
</g>
<g id="road-shields" font-family="PingFang SC, Noto Sans CJK SC, sans-serif" font-size="19" font-weight="900" text-anchor="middle">
  <g transform="translate(1740 1585)"><rect x="-58" y="-20" width="116" height="40" rx="9" fill="#1f7b57" stroke="#fff4dc" stroke-width="4"/><text y="7" fill="#fff">G109 / G6</text></g>
  <g transform="translate(700 1225)"><rect x="-68" y="-20" width="136" height="40" rx="9" fill="#1f7b57" stroke="#fff4dc" stroke-width="4"/><text y="7" fill="#fff">G6 / 茶德</text></g>
  <g transform="translate(520 995)"><rect x="-70" y="-20" width="140" height="40" rx="9" fill="#1f7b57" stroke="#fff4dc" stroke-width="4"/><text y="7" fill="#fff">S20 / G315</text></g>
  <g transform="translate(650 650)"><rect x="-54" y="-20" width="108" height="40" rx="9" fill="#1f7b57" stroke="#fff4dc" stroke-width="4"/><text y="7" fill="#fff">G3011</text></g>
  <g transform="translate(1300 335)"><rect x="-39" y="-20" width="78" height="40" rx="9" fill="#1f7b57" stroke="#fff4dc" stroke-width="4"/><text y="7" fill="#fff">G30</text></g>
  <g transform="translate(1975 720)"><rect x="-72" y="-20" width="144" height="40" rx="9" fill="#1f7b57" stroke="#fff4dc" stroke-width="4"/><text y="7" fill="#fff">G227 / G0611</text></g>
</g>`;

const overlay = `<svg xmlns="http://www.w3.org/2000/svg" width="2800" height="1800" viewBox="40 200 2800 1800">
  <defs>
    <marker id="routeArrow" markerWidth="30" markerHeight="24" refX="25" refY="12" orient="auto" markerUnits="userSpaceOnUse">
      <path d="M0 0 L25 12 L0 24 Z" fill="#e04f32"/>
    </marker>
  </defs>
  ${overlayContent}
</svg>`;

fs.writeFileSync(outputPath, overlay);
console.log(JSON.stringify({
  distanceKm: Math.round(route.distance / 100) / 10,
  durationHours: Math.round(route.duration / 360) / 10,
  originalPoints: coordinates.length,
  simplifiedPoints: simplify(warped).length,
  waypointIndices,
}, null, 2));
