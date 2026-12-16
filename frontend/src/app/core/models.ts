export type Geometry = { type: string; coordinates: unknown };

export interface User {
  id: string;
  email: string;
  full_name: string;
  role: 'user' | 'admin';
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface Project {
  id: string;
  name: string;
  description: string;
  crs: string;
  is_demo: boolean;
  study_area: Geometry | null;
  study_area_km2: number | null;
  layer_count: number;
  run_count: number;
  created_at: string;
  updated_at: string;
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  size: number;
}

export type LayerRole =
  | 'buildings' | 'roads' | 'water' | 'dem' | 'satellite' | 'landcover' | 'boundary' | 'result' | 'other';

export interface Layer {
  id: string;
  project_id: string;
  name: string;
  layer_type: 'vector' | 'raster';
  source_type: 'upload' | 'provider' | 'generated' | 'sample';
  role: LayerRole;
  crs: string;
  bounds: [number, number, number, number] | null;
  feature_count: number | null;
  source_metadata: Record<string, any>;
  created_at: string;
}

export interface UploadPreview {
  layer_type: 'vector' | 'raster';
  name: string;
  crs: string;
  bounds: number[];
  feature_count: number | null;
  geometry_types: string[];
  warnings: string[];
  metadata: Record<string, any>;
  suggested_role: LayerRole;
  preview: any;
}

export type RunStatus = 'queued' | 'running' | 'succeeded' | 'failed' | 'cancelled';

export interface AnalysisRun {
  id: string;
  project_id: string;
  analysis_type: string;
  algorithm_version: string;
  status: RunStatus;
  progress: number;
  steps: { label: string; at: string; progress?: number }[];
  parameters: Record<string, any>;
  input_layer_ids: string[];
  output_layer_ids: string[];
  result: Record<string, any>;
  warnings: string[];
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  completed_at: string | null;
  title: string;
  facts: string[];
}

export interface AgentStep {
  agent: string;
  action: string;
  status: string;
  detail: string;
  run_id?: string;
}

export interface AgentResponse {
  text: string;
  explanation?: string | null;
  kind: 'result' | 'missing' | 'clarification' | 'help';
  steps: AgentStep[];
  facts: string[];
  sources: { name: string; type?: string; origin?: string; date?: string; synthetic?: boolean }[];
  warnings: string[];
  missing_data: string[];
  assumptions: string[];
  recommendations: string[];
  output_layer_ids: string[];
  run_ids: string[];
  report_id: string | null;
  planner?: string;
  execution_status?: string;
  duration_s?: number;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  content: string;
  tool_metadata: AgentResponse | Record<string, never>;
  created_at: string;
}

export interface Report {
  id: string;
  project_id: string;
  analysis_run_id: string | null;
  title: string;
  question: string;
  status: string;
  error_message: string | null;
  created_at: string;
}

export interface Scene {
  id: string;
  datetime: string;
  cloud_cover: number | null;
  platform: string | null;
  mgrs_tile: string | null;
  resolution_m: number;
  has_red_nir: boolean;
}

export interface LegendItem {
  color: string;
  label: string;
}

export const ROLE_LABELS: Record<LayerRole, string> = {
  buildings: 'Bâtiments',
  roads: 'Routes',
  water: "Cours d'eau",
  dem: 'MNT (altitude)',
  satellite: 'Image satellite',
  landcover: 'Occupation du sol',
  boundary: 'Limites',
  result: 'Résultat',
  other: 'Autre',
};

export const STATUS_LABELS: Record<RunStatus, string> = {
  queued: 'En file',
  running: 'En cours',
  succeeded: 'Terminé',
  failed: 'Échec',
  cancelled: 'Annulé',
};
