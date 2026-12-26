/** Central TanStack Query key factory. Prefixes are used for invalidation. */

export const qk = {
  health: () => ['health'] as const,
  workspace: () => ['workspace'] as const,
  overview: () => ['overview'] as const,
  providers: () => ['providers'] as const,

  projectsRoot: () => ['projects'] as const,
  projects: (limit: number) => ['projects', { limit }] as const,
  project: (projectId: string) => ['project', projectId] as const,
  projectResearchRoot: () => ['project-research'] as const,
  projectResearch: (projectId: string) => ['project-research', projectId] as const,

  research: (researchId: string) => ['research', researchId] as const,
  tasks: (researchId: string) => ['research-tasks', researchId] as const,
  events: (researchId: string) => ['research-events', researchId] as const,
  jobs: (researchId: string) => ['research-jobs', researchId] as const,

  sources: (researchId: string) => ['sources', researchId] as const,
  source: (sourceId: string) => ['source', sourceId] as const,
  sourcesAll: () => ['sources', 'all'] as const,

  claims: (researchId: string) => ['claims', researchId] as const,
  claim: (claimId: string) => ['claim', claimId] as const,
  supportAssessments: (claimId: string) => ['support-assessments', claimId] as const,

  hypotheses: (researchId: string) => ['hypotheses', researchId] as const,
  hypothesis: (hypothesisId: string) => ['hypothesis', hypothesisId] as const,
  hypothesisExperiments: (hypothesisId: string) => ['hypothesis-experiments', hypothesisId] as const,

  experiments: (researchId: string) => ['experiments', researchId] as const,
  experiment: (experimentId: string) => ['experiment', experimentId] as const,
  experimentRuns: (experimentId: string) => ['experiment-runs', experimentId] as const,
  run: (runId: string) => ['run', runId] as const,
  runMetrics: (runId: string) => ['run-metrics', runId] as const,

  audits: (researchId: string) => ['audits', researchId] as const,
  reports: (researchId: string) => ['reports', researchId] as const,
  report: (reportId: string) => ['report', reportId] as const,

  knowledgeGraph: (researchId: string) => ['knowledge-graph', researchId] as const,
} as const;
