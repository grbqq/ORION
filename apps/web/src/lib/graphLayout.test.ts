import { describe, expect, it } from 'vitest';

import { GRAPH_VIEW_HEIGHT, GRAPH_VIEW_WIDTH, layoutGraph } from './graphLayout';

describe('layoutGraph', () => {
  it('returns an empty map for no nodes', () => {
    expect(layoutGraph([], []).size).toBe(0);
  });

  it('centers a single node', () => {
    const result = layoutGraph([{ id: 'only' }], []);
    expect(result.get('only')).toEqual({
      x: GRAPH_VIEW_WIDTH / 2,
      y: GRAPH_VIEW_HEIGHT / 2,
    });
  });

  it('keeps every node inside the padded viewBox and finite', () => {
    const nodes = Array.from({ length: 24 }, (_, index) => ({ id: `n${index}` }));
    const edges = nodes.slice(1).map((node, index) => ({ source: `n${index}`, target: node.id }));
    const result = layoutGraph(nodes, edges, { padding: 76 });
    expect(result.size).toBe(24);
    for (const node of nodes) {
      const position = result.get(node.id);
      expect(position).toBeDefined();
      expect(Number.isFinite(position!.x)).toBe(true);
      expect(Number.isFinite(position!.y)).toBe(true);
      expect(position!.x).toBeGreaterThanOrEqual(76);
      expect(position!.x).toBeLessThanOrEqual(GRAPH_VIEW_WIDTH - 76);
      expect(position!.y).toBeGreaterThanOrEqual(76);
      expect(position!.y).toBeLessThanOrEqual(GRAPH_VIEW_HEIGHT - 76);
    }
  });

  it('is deterministic for the same input', () => {
    const nodes = Array.from({ length: 12 }, (_, index) => ({ id: `n${index}` }));
    const edges = [
      { source: 'n0', target: 'n1' },
      { source: 'n1', target: 'n2' },
      { source: 'n2', target: 'n0' },
      { source: 'n3', target: 'n4' },
    ];
    const first = layoutGraph(nodes, edges);
    const second = layoutGraph(nodes, edges);
    for (const node of nodes) {
      expect(first.get(node.id)!.x).toBeCloseTo(second.get(node.id)!.x, 10);
      expect(first.get(node.id)!.y).toBeCloseTo(second.get(node.id)!.y, 10);
    }
  });

  it('ignores self-loops and edges that reference missing nodes', () => {
    const result = layoutGraph(
      [{ id: 'a' }, { id: 'b' }],
      [
        { source: 'a', target: 'a' },
        { source: 'a', target: 'missing' },
        { source: 'a', target: 'b' },
        { source: 'a', target: 'b' },
      ],
      { iterations: 10 },
    );
    expect(result.size).toBe(2);
    expect(Number.isFinite(result.get('a')!.x)).toBe(true);
    expect(Number.isFinite(result.get('b')!.x)).toBe(true);
  });

  it('handles coincident / duplicate ids without producing NaN', () => {
    const result = layoutGraph(
      [{ id: 'dup' }, { id: 'dup' }, { id: 'other' }],
      [{ source: 'dup', target: 'other' }],
      { iterations: 20 },
    );
    expect(result.size).toBe(2);
    for (const position of result.values()) {
      expect(Number.isFinite(position.x)).toBe(true);
      expect(Number.isFinite(position.y)).toBe(true);
    }
  });
});
