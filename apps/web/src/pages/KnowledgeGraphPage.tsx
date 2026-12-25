import { ArrowLeft, ArrowRight, Info, RefreshCw } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { Link } from 'react-router-dom';

import { ResearchStatusChip, StatusChip } from '@/components/common/badges';
import { FeatureUnavailable } from '@/components/common/FeatureUnavailable';
import { JsonDisclosure } from '@/components/common/JsonBlock';
import { ResearchRequiredState } from '@/components/common/ResearchRequiredState';
import { Button, buttonClass } from '@/components/ui/Button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card';
import { EmptyState } from '@/components/ui/EmptyState';
import { ErrorState } from '@/components/ui/ErrorState';
import { PageHeader } from '@/components/ui/PageHeader';
import { Skeleton } from '@/components/ui/Skeleton';
import { Tabs, type TabItem } from '@/components/ui/Tabs';
import { GraphLegend, KnowledgeGraphView } from '@/features/graph/KnowledgeGraphView';
import { useDocumentTitle } from '@/hooks/useDocumentTitle';
import { useMediaQuery } from '@/hooks/useMediaQuery';
import { useKnowledgeGraph, useResearch } from '@/hooks/queries';
import { useResearchSelection } from '@/hooks/useResearchSelection';
import { isEndpointUnavailable } from '@/lib/errors';
import { formatNumber, humanizeToken, truncate } from '@/lib/format';
import {
  CLAIM_SUPPORT,
  EXPERIMENT_STATUS,
  HYPOTHESIS_STATUS,
  KNOWLEDGE_NODE_TYPES,
  REPORT_STATUS,
  RESEARCH_STATUS,
  SOURCE_VERIFICATION,
  knowledgeNodeMeta,
  type StatusMeta,
  type Tone,
} from '@/lib/status';
import type { KnowledgeNode } from '@/types/api';

type GraphViewMode = 'graph' | 'list';

const STATUS_MAPS: Array<Record<string, StatusMeta>> = [
  RESEARCH_STATUS,
  HYPOTHESIS_STATUS,
  EXPERIMENT_STATUS,
  SOURCE_VERIFICATION,
  CLAIM_SUPPORT,
  REPORT_STATUS,
];

/** Best-effort semantic label/tone for a node's status string. */
function nodeStatusMeta(status: string | null | undefined): { label: string; tone: Tone } | null {
  if (!status) return null;
  for (const map of STATUS_MAPS) {
    const meta = (map as Record<string, StatusMeta>)[status];
    if (meta) return { label: meta.label, tone: meta.tone };
  }
  return { label: humanizeToken(status), tone: 'neutral' };
}

/**
 * Knowledge graph: interactive SVG view of the research's nodes and edges,
 * with type filters, zoom/pan, a detail panel, an accessible node/edge list,
 * and backend graph metrics. Falls back to a legend + empty state when the
 * graph has no nodes or the endpoint is not available yet.
 */
export default function KnowledgeGraphPage() {
  useDocumentTitle('Knowledge graph');
  const { selectedId } = useResearchSelection();

  if (!selectedId) {
    return (
      <div className="space-y-6">
        <PageHeader
          eyebrow="Knowledge graph"
          title="Knowledge graph"
          description="See how sources, claims, hypotheses, experiments, results, and conclusions connect for a research investigation."
        />
        <ResearchRequiredState feature="knowledge graph" />
      </div>
    );
  }

  return <GraphExplorer key={selectedId} researchId={selectedId} />;
}

function SummaryStat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg border border-line bg-surface-subtle/40 px-3.5 py-3">
      <dt className="text-[10.5px] font-semibold uppercase tracking-[0.1em] text-muted">{label}</dt>
      <dd className="mt-1 font-serif text-[22px] font-semibold leading-none tracking-tight text-ink">{value}</dd>
    </div>
  );
}

function GraphExplorer({ researchId }: { researchId: string }) {
  const researchQuery = useResearch(researchId);
  const research = researchQuery.data;
  const graphQuery = useKnowledgeGraph(researchId);
  const isDesktop = useMediaQuery('(min-width: 1280px)');
  const detailRef = useRef<HTMLDivElement>(null);

  const [viewMode, setViewMode] = useState<GraphViewMode>('graph');
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);

  const graph = graphQuery.data;
  const nodes = useMemo(() => graph?.nodes ?? [], [graph]);
  const edges = useMemo(() => graph?.edges ?? [], [graph]);
  const nodeById = useMemo(() => {
    const map = new Map<string, KnowledgeNode>();
    for (const node of nodes) map.set(node.id, node);
    return map;
  }, [nodes]);

  // Drop a selection that vanished after a refresh.
  useEffect(() => {
    if (selectedNodeId && graph && !nodeById.has(selectedNodeId)) setSelectedNodeId(null);
  }, [selectedNodeId, graph, nodeById]);

  const selectedNode = selectedNodeId ? nodeById.get(selectedNodeId) ?? null : null;
  const pendingSelectionRef = useRef<string | null>(null);

  const handleSelect = (nodeId: string | null) => {
    setSelectedNodeId(nodeId);
    pendingSelectionRef.current = nodeId;
  };

  useEffect(() => {
    if (!pendingSelectionRef.current) return;
    pendingSelectionRef.current = null;
    if (!isDesktop) {
      window.requestAnimationFrame(() => {
        detailRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' });
      });
    }
  }, [selectedNodeId, isDesktop]);

  const connections = useMemo(() => {
    if (!selectedNode) return [];
    const list: Array<{
      key: string;
      type: string;
      direction: 'outgoing' | 'incoming';
      other: KnowledgeNode | undefined;
      otherId: string;
    }> = [];
    for (const edge of edges) {
      if (edge.source === selectedNode.id) {
        list.push({
          key: `${edge.source}-${edge.target}-${edge.type}`,
          type: edge.type,
          direction: 'outgoing',
          other: nodeById.get(edge.target),
          otherId: edge.target,
        });
      } else if (edge.target === selectedNode.id) {
        list.push({
          key: `${edge.source}-${edge.target}-${edge.type}`,
          type: edge.type,
          direction: 'incoming',
          other: nodeById.get(edge.source),
          otherId: edge.source,
        });
      }
    }
    return list;
  }, [selectedNode, edges, nodeById]);

  const groupedNodes = useMemo(() => {
    const order = Object.keys(KNOWLEDGE_NODE_TYPES) as string[];
    const groups = new Map<string, KnowledgeNode[]>();
    for (const node of nodes) {
      const list = groups.get(node.type) ?? [];
      list.push(node);
      groups.set(node.type, list);
    }
    return Array.from(groups.entries()).sort(([typeA], [typeB]) => {
      const indexA = order.indexOf(typeA);
      const indexB = order.indexOf(typeB);
      return (indexA === -1 ? 99 : indexA) - (indexB === -1 ? 99 : indexB);
    });
  }, [nodes]);

  const summary = graph?.summary;
  const nodeCount = typeof summary?.node_count === 'number' ? summary.node_count : nodes.length;
  const edgeCount = typeof summary?.edge_count === 'number' ? summary.edge_count : edges.length;
  const typeCounts =
    summary?.node_type_counts ??
    nodes.reduce<Record<string, number>>((counts, node) => {
      counts[node.type] = (counts[node.type] ?? 0) + 1;
      return counts;
    }, {});
  const componentCount = summary?.weakly_connected_components;

  const viewTabs: Array<TabItem<GraphViewMode>> = [
    { value: 'graph', label: 'Graph view' },
    { value: 'list', label: 'Node list', count: nodes.length },
  ];

  // The detail panel is rendered in both the data and empty state paths.
  const detailPanel = (
    <div ref={detailRef} id="node-details" className="scroll-mt-20">
      <Card className="overflow-hidden">
      <CardHeader>
        <div>
          <CardTitle>Node details</CardTitle>
          <CardDescription>Type, status, metadata, and recorded connections.</CardDescription>
        </div>
      </CardHeader>
      <CardContent className="pt-4">
        {!selectedNode ? (
          <EmptyState
            compact
            icon={Info}
            title="Select a node"
            description="Click a circle in the graph or pick a node from the node list to see its type, status, metadata, and connections."
          />
        ) : (
          <div className="space-y-5">
            <div>
              <p className="flex items-center gap-2 text-[11.5px] font-medium text-muted">
                <span
                  aria-hidden="true"
                  className="h-2.5 w-2.5 shrink-0 rounded-full"
                  style={{ backgroundColor: knowledgeNodeMeta(selectedNode.type).colorVar }}
                />
                {knowledgeNodeMeta(selectedNode.type).label}
                <span className="font-mono text-[10.5px] text-muted">· {selectedNode.type}</span>
              </p>
              <h3 className="mt-2 font-serif text-lg font-semibold leading-snug tracking-tight text-ink">
                {selectedNode.label}
              </h3>
              <div className="mt-2 flex flex-wrap items-center gap-1.5">
                {selectedNode.status ? (
                  (() => {
                    const meta = nodeStatusMeta(selectedNode.status);
                    return meta ? <StatusChip meta={meta} /> : null;
                  })()
                ) : (
                  <span className="text-[11.5px] text-muted">No status recorded</span>
                )}
              </div>
              <p className="mt-2 break-all font-mono text-[10.5px] leading-5 text-muted">
                {selectedNode.id}
              </p>
            </div>

            {selectedNode.metadata && Object.keys(selectedNode.metadata).length > 0 ? (
              <div>
                <h4 className="eyebrow">Metadata</h4>
                <JsonDisclosure
                  summary="Node metadata (raw)"
                  value={selectedNode.metadata}
                  defaultOpen
                  className="mt-2"
                />
              </div>
            ) : null}

            <div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="eyebrow">Connections</h4>
                <span className="meta-mono">
                  {connections.length} {connections.length === 1 ? 'edge' : 'edges'}
                </span>
              </div>
              {connections.length === 0 ? (
                <p className="mt-2 rounded-lg border border-dashed border-line px-3.5 py-3 text-[13px] leading-5 text-muted">
                  No edges are recorded for this node.
                </p>
              ) : (
                <ul className="mt-2 space-y-1.5">
                  {connections.map((connection) => (
                    <li key={connection.key}>
                      <button
                        type="button"
                        onClick={() => handleSelect(connection.otherId)}
                        disabled={!connection.other}
                        className="flex w-full items-start gap-2.5 rounded-lg border border-line bg-surface-subtle/40 px-3 py-2.5 text-left transition-colors hover:border-line-strong hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50 disabled:cursor-default disabled:opacity-70"
                        aria-label={
                          connection.other
                            ? `${connection.direction === 'outgoing' ? 'Outgoing' : 'Incoming'} ${humanizeToken(connection.type)} edge to ${connection.other.label}. Inspect node.`
                            : 'Connection to a missing node'
                        }
                      >
                        {connection.direction === 'outgoing' ? (
                          <ArrowRight aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted" />
                        ) : (
                          <ArrowLeft aria-hidden="true" className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted" />
                        )}
                        <span className="min-w-0 flex-1">
                          <span className="block text-[11px] font-medium uppercase tracking-[0.08em] text-muted">
                            {connection.direction === 'outgoing' ? 'Outgoing' : 'Incoming'} ·{' '}
                            {humanizeToken(connection.type)}
                          </span>
                          {connection.other ? (
                            <span className="mt-0.5 flex items-center gap-1.5 text-[13px] leading-5 text-ink">
                              <span
                                aria-hidden="true"
                                className="h-2 w-2 shrink-0 rounded-full"
                                style={{ backgroundColor: knowledgeNodeMeta(connection.other.type).colorVar }}
                              />
                              <span className="truncate">{connection.other.label}</span>
                            </span>
                          ) : (
                            <span className="mt-0.5 block break-all font-mono text-[11px] text-muted">
                              {connection.otherId}
                            </span>
                          )}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <Button variant="ghost" size="sm" onClick={() => setSelectedNodeId(null)}>
              Clear selection
            </Button>
          </div>
        )}
        <p className="mt-4 border-t border-line pt-3 text-[11.5px] leading-5 text-muted">
          Edges are recorded relationships between objects (for example a citation or a test). They do
          not by themselves mean that a claim is supported — check the node status and the claim&apos;s
          provenance and support status.
        </p>
      </CardContent>
      </Card>
    </div>
  );

  return (
    <div className="space-y-6">
      <PageHeader
        eyebrow="Knowledge graph"
        title="Knowledge graph"
        description="See how the research question, sources, claims, hypotheses, experiments, results, and conclusions connect. Nodes are colored by type; arrows point from source to target."
        meta={
          <>
            <span className="text-xs text-muted">Research</span>
            <Link to={`/research/${researchId}`} className="link text-[13px]">
              {research?.title ?? 'Open research workspace'}
            </Link>
            {research ? <ResearchStatusChip status={research.status} /> : null}
          </>
        }
        actions={
          <Button
            variant="secondary"
            size="sm"
            leftIcon={<RefreshCw />}
            loading={graphQuery.isFetching}
            onClick={() => void graphQuery.refetch()}
          >
            Refresh graph
          </Button>
        }
      />

      <div className="flex items-start gap-2.5 rounded-xl border border-line bg-surface-subtle/70 px-4 py-3 text-[13px] leading-5 text-ink-soft">
        <Info aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
        <p>
          The graph is derived from stored ORION records. Node statuses and origins are shown as
          recorded; an edge means a relationship exists, not that a claim is verified.
        </p>
      </div>

      {graphQuery.isPending ? (
        <div className="space-y-4" role="status" aria-live="polite">
          <span className="sr-only">Loading knowledge graph…</span>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {Array.from({ length: 4 }, (_, index) => (
              <Skeleton key={index} className="h-[70px] w-full" />
            ))}
          </div>
          <Skeleton className="h-[420px] w-full sm:h-[540px]" />
        </div>
      ) : graphQuery.isError && !isEndpointUnavailable(graphQuery.error) ? (
        <ErrorState error={graphQuery.error} onRetry={() => void graphQuery.refetch()} />
      ) : graphQuery.isError ? (
        <Card className="overflow-hidden">
          <CardHeader>
            <div>
              <CardTitle>Knowledge graph</CardTitle>
              <CardDescription>Nodes and edges for this research.</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-4 pt-4">
            <FeatureUnavailable
              feature="Knowledge graph"
              error={graphQuery.error}
              onRetry={() => void graphQuery.refetch()}
              description="Once the connected API exposes GET /research/{id}/knowledge-graph, this page will draw the sources, claims, hypotheses, experiments, results, and conclusions for this research. Nothing is mocked while you wait."
            />
            <div>
              <p className="eyebrow mb-2">Node types you will see</p>
              <GraphLegend />
            </div>
          </CardContent>
        </Card>
      ) : !graph || nodes.length === 0 ? (
        <Card className="overflow-hidden">
          <CardHeader>
            <div>
              <CardTitle>Knowledge graph</CardTitle>
              <CardDescription>Nodes and edges for this research.</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-4 pt-4">
            <EmptyState
              icon={Info}
              title="No graph nodes yet"
              description="Nodes appear as the research accumulates stored sources, claims, hypotheses, experiments, results, and conclusions. Start or continue the workflow, or add sources in the Literature explorer, then refresh."
              action={
                <Link to={`/research/${researchId}`} className={buttonClass({ variant: 'secondary', size: 'sm' })}>
                  Open research workspace
                </Link>
              }
            />
            <div>
              <p className="eyebrow mb-2">Node types that will appear</p>
              <GraphLegend />
            </div>
          </CardContent>
        </Card>
      ) : (
        <>
          <Card className="overflow-hidden">
            <CardContent className="pt-5">
              <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <SummaryStat label="Nodes" value={formatNumber(nodeCount)} />
                <SummaryStat label="Edges" value={formatNumber(edgeCount)} />
                <SummaryStat
                  label="Node types"
                  value={formatNumber(Object.keys(typeCounts).length)}
                />
                <SummaryStat
                  label="Connected components"
                  value={typeof componentCount === 'number' ? formatNumber(componentCount) : '—'}
                />
              </dl>
              <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-muted">
                <span>Graph metrics are computed server-side.</span>
                {research ? (
                  <Link to={`/research/${researchId}`} className="link">
                    Back to research workspace
                  </Link>
                ) : null}
              </div>
              {summary && Object.keys(summary).length > 0 ? (
                <JsonDisclosure summary="Graph metrics (raw JSON)" value={summary} className="mt-3" />
              ) : null}
            </CardContent>
          </Card>

          <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
            <div className="min-w-0">
              <Card className="overflow-hidden">
                <div className="px-5 pt-4">
                  <Tabs
                    items={viewTabs}
                    value={viewMode}
                    onValueChange={setViewMode}
                    ariaLabel="Knowledge graph view"
                  />
                </div>
                <CardContent className="pt-4">
                  {viewMode === 'graph' ? (
                    <div role="tabpanel" aria-label="Graph view">
                      <KnowledgeGraphView
                        nodes={nodes}
                        edges={edges}
                        selectedId={selectedNodeId}
                        onSelect={handleSelect}
                      />
                    </div>
                  ) : (
                    <div role="tabpanel" aria-label="Node list" className="space-y-5">
                      {groupedNodes.map(([type, group]) => (
                        <section key={type} aria-label={`${knowledgeNodeMeta(type).label} nodes`}>
                          <div className="flex flex-wrap items-center gap-2">
                            <span
                              aria-hidden="true"
                              className="h-2.5 w-2.5 rounded-full"
                              style={{ backgroundColor: knowledgeNodeMeta(type).colorVar }}
                            />
                            <h3 className="text-[13px] font-semibold text-ink">
                              {knowledgeNodeMeta(type).label}
                            </h3>
                            <span className="meta-mono">{group.length}</span>
                          </div>
                          <ul className="mt-2 grid gap-2 sm:grid-cols-2">
                            {group.map((node) => {
                              const active = node.id === selectedNodeId;
                              return (
                                <li key={node.id}>
                                  <button
                                    type="button"
                                    onClick={() => handleSelect(node.id)}
                                    aria-pressed={active}
                                    className={[
                                      'flex h-full w-full flex-col items-start gap-1.5 rounded-lg border px-3 py-2.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent/50',
                                      active
                                        ? 'border-accent/40 bg-accent-soft/40'
                                        : 'border-line bg-surface hover:border-line-strong hover:bg-surface-subtle',
                                    ].join(' ')}
                                  >
                                    <span className="line-clamp-2 text-[13px] font-medium leading-5 text-ink">
                                      {node.label}
                                    </span>
                                    <span className="flex flex-wrap items-center gap-1.5">
                                      {node.status ? (
                                        (() => {
                                          const meta = nodeStatusMeta(node.status);
                                          return meta ? <StatusChip meta={meta} /> : null;
                                        })()
                                      ) : (
                                        <span className="text-[11px] text-muted">No status</span>
                                      )}
                                      <span className="font-mono text-[10px] text-muted">
                                        {truncate(node.id, 26)}
                                      </span>
                                    </span>
                                  </button>
                                </li>
                              );
                            })}
                          </ul>
                        </section>
                      ))}

                      <details className="rounded-lg border border-line bg-surface-subtle/50">
                        <summary className="cursor-pointer list-none rounded-lg px-3.5 py-3 text-[13px] font-medium text-ink-soft transition-colors hover:text-ink [&::-webkit-details-marker]:hidden">
                          All relationships ({edges.length})
                        </summary>
                        <div className="max-h-80 overflow-auto border-t border-line p-3">
                          <table className="w-full min-w-[480px] border-collapse text-left text-xs">
                            <thead>
                              <tr className="border-b border-line">
                                <th scope="col" className="px-2 py-2 text-[10.5px] font-semibold uppercase tracking-[0.1em] text-muted">
                                  Source
                                </th>
                                <th scope="col" className="px-2 py-2 text-[10.5px] font-semibold uppercase tracking-[0.1em] text-muted">
                                  Relationship
                                </th>
                                <th scope="col" className="px-2 py-2 text-[10.5px] font-semibold uppercase tracking-[0.1em] text-muted">
                                  Target
                                </th>
                              </tr>
                            </thead>
                            <tbody>
                              {edges.map((edge, index) => (
                                <tr key={`${edge.source}-${edge.target}-${edge.type}-${index}`} className="border-b border-line last:border-b-0">
                                  <td className="px-2 py-2 text-ink-soft">
                                    {nodeById.get(edge.source)?.label ?? edge.source}
                                  </td>
                                  <td className="whitespace-nowrap px-2 py-2 font-mono text-[10.5px] text-muted">
                                    {edge.type}
                                  </td>
                                  <td className="px-2 py-2 text-ink-soft">
                                    {nodeById.get(edge.target)?.label ?? edge.target}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </details>
                    </div>
                  )}
                </CardContent>
              </Card>
            </div>
            <aside className="min-w-0">{detailPanel}</aside>
          </div>
        </>
      )}
    </div>
  );
}
