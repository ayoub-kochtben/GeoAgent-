import { HttpClient, HttpParams, HttpResponse } from '@angular/common/http';
import { Injectable, inject } from '@angular/core';
import type { FeatureCollection } from 'geojson';
import { Observable, map } from 'rxjs';
import {
  AnalysisRun, ChatMessage, Layer, LayerRole, LegendItem, Page, Project, Report, Scene, UploadPreview, User,
} from './models';

const API = '/api/v1';

export interface RasterPreview {
  url: string;
  bounds: [[number, number], [number, number]];
  legend: LegendItem[];
}

@Injectable({ providedIn: 'root' })
export class ApiService {
  private http = inject(HttpClient);

  // ------------------------------------------------------------ projets
  projects(page = 1, size = 50, q = ''): Observable<Page<Project>> {
    let params = new HttpParams().set('page', page).set('size', size);
    if (q) params = params.set('q', q);
    return this.http.get<Page<Project>>(`${API}/projects`, { params });
  }
  project(id: string): Observable<Project> {
    return this.http.get<Project>(`${API}/projects/${id}`);
  }
  createProject(body: { name: string; description?: string; study_area?: unknown }): Observable<Project> {
    return this.http.post<Project>(`${API}/projects`, body);
  }
  updateProject(id: string, body: Record<string, unknown>): Observable<Project> {
    return this.http.patch<Project>(`${API}/projects/${id}`, body);
  }
  deleteProject(id: string): Observable<void> {
    return this.http.delete<void>(`${API}/projects/${id}`);
  }
  demoProject(): Observable<Project> {
    return this.http.post<Project>(`${API}/demo/project`, {});
  }

  // ------------------------------------------------------------ couches
  layers(projectId: string): Observable<Layer[]> {
    return this.http.get<Layer[]>(`${API}/projects/${projectId}/layers`);
  }
  previewUpload(projectId: string, file: File, crs?: string, repair = false): Observable<UploadPreview> {
    return this.http.post<UploadPreview>(`${API}/projects/${projectId}/layers/preview`, this.form(file, { crs, repair }));
  }
  upload(projectId: string, file: File, opts: { crs?: string; repair?: boolean; role?: LayerRole; name?: string }): Observable<Layer> {
    return this.http.post<Layer>(`${API}/projects/${projectId}/layers/upload`, this.form(file, opts));
  }
  updateLayer(id: string, body: { name?: string; role?: LayerRole }): Observable<Layer> {
    return this.http.patch<Layer>(`${API}/layers/${id}`, body);
  }
  deleteLayer(id: string): Observable<void> {
    return this.http.delete<void>(`${API}/layers/${id}`);
  }
  layerGeojson(id: string): Observable<FeatureCollection> {
    return this.http.get<FeatureCollection>(`${API}/layers/${id}/geojson`);
  }
  rasterPreview(id: string): Observable<RasterPreview> {
    return this.http.get(`${API}/layers/${id}/preview.png`, { responseType: 'blob', observe: 'response' }).pipe(
      map((r: HttpResponse<Blob>) => ({
        url: URL.createObjectURL(r.body as Blob),
        bounds: JSON.parse(r.headers.get('X-Bounds') ?? '[[0,0],[0,0]]'),
        legend: JSON.parse(r.headers.get('X-Legend') ?? '[]'),
      })),
    );
  }

  // ------------------------------------------------------------ analyses
  startAnalysis(projectId: string, type: string, params: Record<string, unknown>): Observable<AnalysisRun> {
    return this.http.post<AnalysisRun>(`${API}/projects/${projectId}/analysis/${type}`, params);
  }
  runs(projectId: string, opts: { type?: string; size?: number } = {}): Observable<Page<AnalysisRun>> {
    let params = new HttpParams().set('size', opts.size ?? 50);
    if (opts.type) params = params.set('analysis_type', opts.type);
    return this.http.get<Page<AnalysisRun>>(`${API}/projects/${projectId}/analysis`, { params });
  }
  run(id: string): Observable<AnalysisRun> {
    return this.http.get<AnalysisRun>(`${API}/analysis/${id}`);
  }
  cancelRun(id: string): Observable<AnalysisRun> {
    return this.http.post<AnalysisRun>(`${API}/analysis/${id}/cancel`, {});
  }

  // ------------------------------------------------------------ assistant
  chat(projectId: string, message: string, conversationId?: string | null) {
    return this.http.post<{ conversation_id: string; message: ChatMessage }>(
      `${API}/projects/${projectId}/assistant/chat`,
      { message, conversation_id: conversationId ?? null },
    );
  }
  conversations(projectId: string) {
    return this.http.get<{ id: string; title: string; created_at: string; message_count: number }[]>(
      `${API}/projects/${projectId}/conversations`,
    );
  }
  conversation(id: string) {
    return this.http.get<{ id: string; messages: ChatMessage[] }>(`${API}/conversations/${id}`);
  }

  // ------------------------------------------------------------ rapports
  createReport(projectId: string, body: { analysis_run_id?: string | null; title?: string; question?: string }): Observable<Report> {
    return this.http.post<Report>(`${API}/projects/${projectId}/reports`, body);
  }
  reports(projectId?: string): Observable<Page<Report>> {
    let params = new HttpParams().set('size', 100);
    if (projectId) params = params.set('project_id', projectId);
    return this.http.get<Page<Report>>(`${API}/reports`, { params });
  }
  /** Télécharge un fichier protégé (jeton) puis déclenche l'enregistrement côté navigateur. */
  download(url: string, filename: string): void {
    this.http.get(url, { responseType: 'blob' }).subscribe((blob) => {
      const a = document.createElement('a');
      a.href = URL.createObjectURL(blob);
      a.download = filename;
      a.click();
      setTimeout(() => URL.revokeObjectURL(a.href), 2000);
    });
  }

  // ------------------------------------------------------------ satellite
  searchScenes(projectId: string, body: { start: string; end: string; max_cloud: number }) {
    return this.http.post<{ available: boolean; message?: string; scenes: Scene[] }>(
      `${API}/projects/${projectId}/satellite/search`, body,
    );
  }
  importScene(projectId: string, itemId: string): Observable<Layer> {
    return this.http.post<Layer>(`${API}/projects/${projectId}/satellite/import`, { item_id: itemId });
  }

  // ------------------------------------------------------------ système
  dashboard(): Observable<any> {
    return this.http.get(`${API}/dashboard`);
  }
  health(): Observable<any> {
    return this.http.get(`${API}/health`);
  }
  geocode(q: string) {
    return this.http.get<{ results: { label: string; lat: number; lon: number; bbox: number[] | null }[]; message?: string }>(
      `${API}/geocode`, { params: { q } },
    );
  }
  adminUsers(): Observable<User[]> {
    return this.http.get<User[]>(`${API}/admin/users`);
  }
  adminPatchUser(id: string, body: { role?: string; is_active?: boolean }): Observable<User> {
    return this.http.patch<User>(`${API}/admin/users/${id}`, body);
  }
  adminStatus(): Observable<any> {
    return this.http.get(`${API}/admin/status`);
  }
  adminAudit(): Observable<any[]> {
    return this.http.get<any[]>(`${API}/admin/audit`, { params: { limit: 100 } });
  }

  private form(file: File, fields: Record<string, unknown>): FormData {
    const fd = new FormData();
    fd.append('file', file, file.name);
    for (const [k, v] of Object.entries(fields)) {
      if (v !== undefined && v !== null && v !== '') fd.append(k, String(v));
    }
    return fd;
  }
}
