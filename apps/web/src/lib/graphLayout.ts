/**
 * Deterministic, dependency-free force-directed layout for the knowledge graph.
 *
 * The simulation runs synchronously (no animation loop): repulsion between all
 * nodes, spring attraction along edges, gravity toward the centre, then a
 * final fit into the SVG viewBox with padding. Same input → same output, which
 * keeps the graph stable across re-renders and makes the helper unit-testable.
 */

export interface LayoutNode {
  id: string;
}

export interface LayoutEdge {
  source: string;
  target: string;
}

export interface GraphPosition {
  x: number;
  y: number;
}

export interface GraphLayoutOptions {
  width?: number;
  height?: number;
  padding?: number;
  iterations?: number;
}

export const GRAPH_VIEW_WIDTH = 960;
export const GRAPH_VIEW_HEIGHT = 640;

const DEFAULTS = {
  width: GRAPH_VIEW_WIDTH,
  height: GRAPH_VIEW_HEIGHT,
  padding: 76,
};

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

export function layoutGraph(
  nodes: LayoutNode[],
  edges: LayoutEdge[],
  options: GraphLayoutOptions = {},
): Map<string, GraphPosition> {
  const width = options.width ?? DEFAULTS.width;
  const height = options.height ?? DEFAULTS.height;
  const padding = options.padding ?? DEFAULTS.padding;
  const iterations = options.iterations ?? (nodes.length > 160 ? 120 : 220);
  const result = new Map<string, GraphPosition>();
  const count = nodes.length;
  if (count === 0) return result;

  const centerX = width / 2;
  const centerY = height / 2;

  if (count === 1) {
    result.set(nodes[0]!.id, { x: centerX, y: centerY });
    return result;
  }

  // Deterministic initial placement: a phyllotaxis-like spiral around the centre.
  const positions = new Map<string, GraphPosition>();
  nodes.forEach((node, index) => {
    const angle = index * 2.399963229728653; // golden angle (radians)
    const radius = 18 * Math.sqrt(index + 1) + (index % 5) * 6;
    positions.set(node.id, {
      x: centerX + Math.cos(angle) * radius,
      y: centerY + Math.sin(angle) * radius,
    });
  });

  // Unique edges between known, distinct nodes.
  const seen = new Set<string>();
  const validEdges: LayoutEdge[] = [];
  for (const edge of edges) {
    if (edge.source === edge.target) continue;
    if (!positions.has(edge.source) || !positions.has(edge.target)) continue;
    const key = `${edge.source}→${edge.target}`;
    if (seen.has(key)) continue;
    seen.add(key);
    validEdges.push(edge);
  }

  const ids = nodes.map((node) => node.id);
  const repulsion = 5200;
  const springLength = 140;
  const springStrength = 0.016;
  const gravity = 0.006;
  const maxStep = 26;

  for (let iteration = 0; iteration < iterations; iteration += 1) {
    const displacement = new Map<string, GraphPosition>();
    for (const id of ids) displacement.set(id, { x: 0, y: 0 });

    // Repulsion between every pair.
    for (let i = 0; i < count; i += 1) {
      const idA = ids[i]!;
      const a = positions.get(idA)!;
      const dA = displacement.get(idA)!;
      for (let j = i + 1; j < count; j += 1) {
        const idB = ids[j]!;
        const b = positions.get(idB)!;
        const dB = displacement.get(idB)!;
        let dx = a.x - b.x;
        let dy = a.y - b.y;
        let distanceSquared = dx * dx + dy * dy;
        if (distanceSquared < 1e-4) {
          // Coincident nodes: nudge deterministically in different directions.
          dx = ((i % 5) - 2) * 0.7 + 0.3;
          dy = ((j % 5) - 2) * 0.7 + 0.3;
          distanceSquared = dx * dx + dy * dy;
        }
        const distance = Math.sqrt(distanceSquared);
        const force = repulsion / distanceSquared;
        const fx = (dx / distance) * force;
        const fy = (dy / distance) * force;
        dA.x += fx;
        dA.y += fy;
        dB.x -= fx;
        dB.y -= fy;
      }
    }

    // Spring attraction along edges.
    for (const edge of validEdges) {
      const a = positions.get(edge.source)!;
      const b = positions.get(edge.target)!;
      const dA = displacement.get(edge.source)!;
      const dB = displacement.get(edge.target)!;
      const dx = b.x - a.x;
      const dy = b.y - a.y;
      const distance = Math.max(0.01, Math.sqrt(dx * dx + dy * dy));
      const force = (distance - springLength) * springStrength;
      const fx = (dx / distance) * force;
      const fy = (dy / distance) * force;
      dA.x += fx;
      dA.y += fy;
      dB.x -= fx;
      dB.y -= fy;
    }

    // Gravity + bounded step.
    for (const id of ids) {
      const position = positions.get(id)!;
      const delta = displacement.get(id)!;
      delta.x += (centerX - position.x) * gravity;
      delta.y += (centerY - position.y) * gravity;
      const step = Math.sqrt(delta.x * delta.x + delta.y * delta.y);
      const scale = step > maxStep ? maxStep / step : 1;
      position.x += delta.x * scale;
      position.y += delta.y * scale;
    }
  }

  // Fit the simulation bounds into the viewBox with padding for labels.
  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  for (const id of ids) {
    const position = positions.get(id)!;
    minX = Math.min(minX, position.x);
    maxX = Math.max(maxX, position.x);
    minY = Math.min(minY, position.y);
    maxY = Math.max(maxY, position.y);
  }
  const spanX = maxX - minX;
  const spanY = maxY - minY;
  const availableWidth = Math.max(1, width - padding * 2);
  const availableHeight = Math.max(1, height - padding * 2);
  const scale = Math.min(
    spanX > 1e-6 ? availableWidth / spanX : Number.POSITIVE_INFINITY,
    spanY > 1e-6 ? availableHeight / spanY : Number.POSITIVE_INFINITY,
  );
  const safeScale = Number.isFinite(scale) ? scale : 1;
  const offsetX = (width - spanX * safeScale) / 2;
  const offsetY = (height - spanY * safeScale) / 2;
  for (const id of ids) {
    const position = positions.get(id)!;
    result.set(id, {
      x: clamp(offsetX + (position.x - minX) * safeScale, padding, width - padding),
      y: clamp(offsetY + (position.y - minY) * safeScale, padding, height - padding),
    });
  }
  return result;
}
