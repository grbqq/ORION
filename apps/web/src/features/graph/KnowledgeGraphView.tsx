import { Maximize2, ZoomIn, ZoomOut } from 'lucide-react';
import {
  useId,
  useMemo,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
} from 'react';

import { Button } from '@/components/ui/Button';
import { cn } from '@/lib/cn';
import { truncate } from '@/lib/format';
import { GRAPH_VIEW_HEIGHT, GRAPH_VIEW_WIDTH, layoutGraph } from '@/lib/graphLayout';
import { KNOWLEDGE_NODE_TYPES, knowledgeNodeMeta } from '@/lib/status';
import type { KnowledgeEdge, KnowledgeNode, KnowledgeNodeType } from '@/types/api';

const STANDARD_TYPES = Object.keys(KNOWLEDGE_NODE_TYPES) as KnowledgeNodeType[];
const NODE_RADIUS = 13;
const MIN_SCALE = 0.6;
const MAX_SCALE = 3;

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value));
}

interface GraphLegendProps {
  counts?: Record<string, number>;
  hiddenTypes?: ReadonlySet<string>;
  onToggle?: (type: string) => void;
  className?: string;
}

/**
 * Node-type legend. With `onToggle` it becomes a filter: each chip toggles the
 * visibility of that node type and exposes `aria-pressed`. Without it the
 * legend is a static explanation (used before a graph exists).
 */
export function GraphLegend({ counts, hiddenTypes, onToggle, className }: GraphLegendProps) {
  const present = counts ? Object.keys(counts) : [];
  const standardPresent = STANDARD_TYPES.filter((type) => present.includes(type));
  const extraPresent = present.filter((type) => !(type in KNOWLEDGE_NODE_TYPES));
  const displayTypes = onToggle
    ? [...standardPresent, ...extraPresent]
    : [...STANDARD_TYPES, ...extraPresent];

  return (
    <ul aria-label="Node types" className={cn('flex flex-wrap gap-1.5', className)}>
      {displayTypes.map((type) => {
        const meta = knowledgeNodeMeta(type);
        const count = counts?.[type];
        const hidden = hiddenTypes?.has(type) ?? false;
        const content = (
          <>
            <span
              aria-hidden="true"
              className="h-2.5 w-2.5 shrink-0 rounded-full"
              style={{ backgroundColor: meta.colorVar }}
            />
            <span>{meta.label}</span>
            {onToggle && count !== undefined ? (
              <span className="font-mono text-[10px] text-muted">{count}</span>
            ) : null}
          </>
        );
        return (
          <li key={type}>
            {onToggle ? (
              <button
                type="button"
                onClick={() => onToggle(type)}
                aria-pressed={!hidden}
                title={hidden ? `Show ${meta.label} nodes` : `Hide ${meta.label} nodes`}
                className={cn(
                  'inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[11.5px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50',
                  hidden
                    ? 'border-dashed border-line bg-transparent text-muted/70 line-through'
                    : 'border-line bg-surface text-ink-soft hover:border-line-strong hover:bg-surface-subtle',
                )}
              >
                {content}
              </button>
            ) : (
              <span className="inline-flex items-center gap-1.5 rounded-md border border-line bg-surface px-2 py-1 text-[11.5px] font-medium text-ink-soft">
                {content}
              </span>
            )}
          </li>
        );
      })}
    </ul>
  );
}

interface KnowledgeGraphViewProps {
  nodes: KnowledgeNode[];
  edges: KnowledgeEdge[];
  selectedId: string | null;
  onSelect: (nodeId: string | null) => void;
}

/**
 * Lightweight SVG graph (no charting/graph library): deterministic force
 * layout computed once per data change, type filters, pan + zoom, and
 * keyboard-focusable nodes. Edges are drawn first, trimmed to the node
 * boundary, with arrowheads; selecting a node highlights its neighbourhood and
 * labels its incident edges.
 */
export function KnowledgeGraphView({ nodes, edges, selectedId, onSelect }: KnowledgeGraphViewProps) {
  const rawId = useId();
  const markerBase = rawId.replace(/[^a-zA-Z0-9_-]/g, '');
  const arrowId = `${markerBase}-arrow`;
  const arrowActiveId = `${markerBase}-arrow-active`;
  const svgRef = useRef<SVGSVGElement>(null);
  const dragRef = useRef<{
    pointerId: number;
    startX: number;
    startY: number;
    originTx: number;
    originTy: number;
  } | null>(null);

  const [hiddenTypes, setHiddenTypes] = useState<Set<string>>(new Set());
  const [view, setView] = useState({ scale: 1, tx: 0, ty: 0 });

  const positions = useMemo(
    () =>
      layoutGraph(
        nodes.map((node) => ({ id: node.id })),
        edges.map((edge) => ({ source: edge.source, target: edge.target })),
      ),
    [nodes, edges],
  );
  const typeCounts = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const node of nodes) counts[node.type] = (counts[node.type] ?? 0) + 1;
    return counts;
  }, [nodes]);

  const visibleIds = useMemo(
    () => new Set(nodes.filter((node) => !hiddenTypes.has(node.type)).map((node) => node.id)),
    [nodes, hiddenTypes],
  );
  const visibleNodes = useMemo(() => nodes.filter((node) => visibleIds.has(node.id)), [nodes, visibleIds]);
  const visibleEdges = useMemo(
    () =>
      edges.filter(
        (edge) => edge.source !== edge.target && visibleIds.has(edge.source) && visibleIds.has(edge.target),
      ),
    [edges, visibleIds],
  );

  const neighborIds = useMemo(() => {
    if (!selectedId || !visibleIds.has(selectedId)) return null;
    const set = new Set<string>([selectedId]);
    for (const edge of visibleEdges) {
      if (edge.source === selectedId) set.add(edge.target);
      if (edge.target === selectedId) set.add(edge.source);
    }
    return set;
  }, [selectedId, visibleEdges, visibleIds]);

  const toggleType = (type: string) => {
    setHiddenTypes((current) => {
      const next = new Set(current);
      if (next.has(type)) next.delete(type);
      else next.add(type);
      return next;
    });
  };

  const resetView = () => setView({ scale: 1, tx: 0, ty: 0 });

  const zoomBy = (factor: number) => {
    setView((current) => {
      const nextScale = clamp(current.scale * factor, MIN_SCALE, MAX_SCALE);
      const ratio = nextScale / current.scale;
      if (ratio === 1) return current;
      const cx = GRAPH_VIEW_WIDTH / 2;
      const cy = GRAPH_VIEW_HEIGHT / 2;
      return {
        scale: nextScale,
        tx: cx - (cx - current.tx) * ratio,
        ty: cy - (cy - current.ty) * ratio,
      };
    });
  };

  const handlePointerDown = (event: ReactPointerEvent<SVGSVGElement>) => {
    const target = event.target as Element;
    if (target.closest('[data-graph-node]')) return;
    if (event.pointerType === 'mouse' && event.button !== 0) return;
    dragRef.current = {
      pointerId: event.pointerId,
      startX: event.clientX,
      startY: event.clientY,
      originTx: view.tx,
      originTy: view.ty,
    };
    try {
      event.currentTarget.setPointerCapture(event.pointerId);
    } catch {
      /* pointer capture is best-effort */
    }
  };

  const handlePointerMove = (event: ReactPointerEvent<SVGSVGElement>) => {
    const drag = dragRef.current;
    if (!drag || drag.pointerId !== event.pointerId) return;
    const svg = svgRef.current;
    if (!svg) return;
    const width = svg.getBoundingClientRect().width || GRAPH_VIEW_WIDTH;
    const unitsPerPixel = GRAPH_VIEW_WIDTH / Math.max(1, width);
    const dx = (event.clientX - drag.startX) * unitsPerPixel;
    const dy = (event.clientY - drag.startY) * unitsPerPixel;
    setView((current) => ({ ...current, tx: drag.originTx + dx, ty: drag.originTy + dy }));
  };

  const endPan = (event: ReactPointerEvent<SVGSVGElement>) => {
    if (dragRef.current?.pointerId !== event.pointerId) return;
    dragRef.current = null;
    try {
      event.currentTarget.releasePointerCapture(event.pointerId);
    } catch {
      /* already released */
    }
  };

  const allHidden = visibleNodes.length === 0;
  const hasHiddenTypes = hiddenTypes.size > 0 && Object.keys(typeCounts).some((type) => hiddenTypes.has(type));

  return (
    <div className="space-y-3">
      <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0 flex-1">
          <p className="eyebrow mb-2">Node types — select to filter</p>
          <GraphLegend
            counts={typeCounts}
            hiddenTypes={hiddenTypes}
            onToggle={toggleType}
          />
          {hasHiddenTypes ? (
            <button
              type="button"
              onClick={() => setHiddenTypes(new Set())}
              className="mt-2 text-xs font-medium text-accent underline underline-offset-2 hover:no-underline"
            >
              Show all node types
            </button>
          ) : null}
        </div>
        <div className="flex shrink-0 items-center gap-1.5" role="group" aria-label="Graph zoom controls">
          <Button
            variant="secondary"
            size="icon"
            aria-label="Zoom in"
            title="Zoom in"
            onClick={() => zoomBy(1.25)}
            disabled={view.scale >= MAX_SCALE - 0.001}
          >
            <ZoomIn aria-hidden="true" className="h-4 w-4" />
          </Button>
          <Button
            variant="secondary"
            size="icon"
            aria-label="Zoom out"
            title="Zoom out"
            onClick={() => zoomBy(0.8)}
            disabled={view.scale <= MIN_SCALE + 0.001}
          >
            <ZoomOut aria-hidden="true" className="h-4 w-4" />
          </Button>
          <Button
            variant="secondary"
            size="icon"
            aria-label="Reset zoom and pan"
            title="Reset zoom and pan"
            onClick={resetView}
          >
            <Maximize2 aria-hidden="true" className="h-4 w-4" />
          </Button>
        </div>
      </div>

      <div className="relative overflow-hidden rounded-xl border border-line bg-surface-subtle/40">
        <svg
          ref={svgRef}
          viewBox={`0 0 ${GRAPH_VIEW_WIDTH} ${GRAPH_VIEW_HEIGHT}`}
          role="group"
          aria-label={`Knowledge graph with ${visibleNodes.length} visible nodes and ${visibleEdges.length} visible edges. Focus a node and press Enter to inspect it.`}
          className="h-[420px] w-full cursor-grab touch-none select-none active:cursor-grabbing sm:h-[540px]"
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={endPan}
          onPointerCancel={endPan}
        >
          <defs>
            <marker
              id={arrowId}
              viewBox="0 0 10 10"
              markerWidth="9"
              markerHeight="9"
              refX="9"
              refY="5"
              orient="auto"
              markerUnits="userSpaceOnUse"
            >
              <path d="M 0 0 L 10 5 L 0 10 z" fill="rgb(var(--line-strong))" />
            </marker>
            <marker
              id={arrowActiveId}
              viewBox="0 0 10 10"
              markerWidth="11"
              markerHeight="11"
              refX="9"
              refY="5"
              orient="auto"
              markerUnits="userSpaceOnUse"
            >
              <path d="M 0 0 L 10 5 L 0 10 z" fill="rgb(var(--accent))" />
            </marker>
          </defs>

          <g transform={`translate(${view.tx} ${view.ty}) scale(${view.scale})`}>
            {/* Edges */}
            {visibleEdges.map((edge, index) => {
              const source = positions.get(edge.source);
              const target = positions.get(edge.target);
              if (!source || !target) return null;
              const dx = target.x - source.x;
              const dy = target.y - source.y;
              const distance = Math.hypot(dx, dy);
              if (distance < NODE_RADIUS * 2 + 16) return null;
              const ux = dx / distance;
              const uy = dy / distance;
              const connected = !selectedId || edge.source === selectedId || edge.target === selectedId;
              const highlighted = Boolean(selectedId) && connected;
              const dimmed = neighborIds !== null && !connected;
              const x1 = source.x + ux * (NODE_RADIUS + 3);
              const y1 = source.y + uy * (NODE_RADIUS + 3);
              const x2 = target.x - ux * (NODE_RADIUS + 8);
              const y2 = target.y - uy * (NODE_RADIUS + 8);
              return (
                <g key={`${edge.source}-${edge.target}-${edge.type}-${index}`}>
                  <line
                    x1={x1}
                    y1={y1}
                    x2={x2}
                    y2={y2}
                    stroke={highlighted ? 'rgb(var(--accent))' : 'rgb(var(--line-strong))'}
                    strokeWidth={highlighted ? 1.7 : 1.1}
                    strokeOpacity={dimmed ? 0.12 : 0.85}
                    markerEnd={`url(#${highlighted ? arrowActiveId : arrowId})`}
                  />
                  {highlighted ? (
                    <text
                      x={(source.x + target.x) / 2}
                      y={(source.y + target.y) / 2 - 6}
                      textAnchor="middle"
                      fontSize={9.5}
                      fontWeight={500}
                      fill="rgb(var(--accent))"
                      stroke="rgb(var(--surface))"
                      strokeWidth={3}
                      paintOrder="stroke"
                      style={{ pointerEvents: 'none' }}
                    >
                      {truncate(edge.type.replace(/_/g, ' ').toLowerCase(), 26)}
                    </text>
                  ) : null}
                </g>
              );
            })}

            {/* Nodes */}
            {visibleNodes.map((node) => {
              const position = positions.get(node.id);
              if (!position) return null;
              const meta = knowledgeNodeMeta(node.type);
              const isSelected = node.id === selectedId;
              const isDimmed = neighborIds !== null && !neighborIds.has(node.id);
              const label = truncate(node.label || node.id, 28);
              return (
                <g
                  key={node.id}
                  data-graph-node
                  transform={`translate(${position.x} ${position.y})`}
                  role="button"
                  tabIndex={0}
                  aria-label={`${meta.label}: ${node.label}${node.status ? ` — ${node.status}` : ''}`}
                  aria-pressed={isSelected}
                  opacity={isDimmed ? 0.32 : 1}
                  className="group cursor-pointer focus-visible:outline-none"
                  onClick={(event) => {
                    event.stopPropagation();
                    onSelect(node.id);
                  }}
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') {
                      event.preventDefault();
                      onSelect(node.id);
                    }
                  }}
                >
                  <title>
                    {meta.label}: {node.label}
                    {node.status ? ` (${node.status})` : ''}
                  </title>
                  <circle
                    r={NODE_RADIUS + 5}
                    className="pointer-events-none fill-none stroke-accent opacity-0 transition-opacity group-hover:opacity-50 group-focus-visible:opacity-100"
                    strokeWidth={1.5}
                  />
                  {isSelected ? (
                    <circle
                      r={NODE_RADIUS + 5}
                      className="pointer-events-none fill-none stroke-accent"
                      strokeWidth={2}
                    />
                  ) : null}
                  <circle
                    r={NODE_RADIUS}
                    fill={meta.colorVar}
                    stroke="rgb(var(--surface))"
                    strokeWidth={2.5}
                  />
                  {isSelected ? <circle r={3.5} fill="rgb(var(--surface))" /> : null}
                  <text
                    y={NODE_RADIUS + 15}
                    textAnchor="middle"
                    fontSize={11}
                    fontWeight={isSelected ? 600 : 400}
                    fill="rgb(var(--ink-soft))"
                    stroke="rgb(var(--surface))"
                    strokeWidth={3.5}
                    paintOrder="stroke"
                    style={{ pointerEvents: 'none' }}
                  >
                    {label}
                  </text>
                </g>
              );
            })}
          </g>
        </svg>

        {allHidden ? (
          <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-surface/85 px-6 text-center">
            <p className="text-sm text-muted">
              Every node type is hidden. Re-enable a type in the legend to see nodes.
            </p>
            <Button variant="secondary" size="sm" onClick={() => setHiddenTypes(new Set())}>
              Show all node types
            </Button>
          </div>
        ) : null}
      </div>

      <p className="text-[11.5px] leading-5 text-muted">
        Drag empty space to pan; use the buttons to zoom. Each circle is a node colored by type; arrows
        point from source to target. Tab to a node and press Enter to inspect it. Hover a node for its
        full label and status.
      </p>
    </div>
  );
}
