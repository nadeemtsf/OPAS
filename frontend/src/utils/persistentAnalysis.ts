import { validateWindowResponse } from './windowSearch';
import type { WindowDiagnostics, WindowSearchResponse } from '../types';

type Parameters = {target_lat:number;target_lon:number;target_alt:number;inclination:number;search_hours:number};
const storageKey = 'opas.analysis.v1';
type Saved = {base:string;parameters:Parameters;token:string;job_id?:string};

function read(): Saved | null {
  try { return JSON.parse(sessionStorage.getItem(storageKey) || 'null'); } catch { return null; }
}
export function savedAnalysisParameters(base:string): Parameters | null {
  const saved=read();
  if (!saved || saved.base!==base || !saved.parameters) return null;
  const p=saved.parameters;
  return [p.target_lat,p.target_lon,p.target_alt,p.inclination,p.search_hours].every(Number.isFinite) ? p : null;
}
function save(value: Saved) { sessionStorage.setItem(storageKey, JSON.stringify(value)); }
async function checked(response: Response) {
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || `Analysis request failed (HTTP ${response.status}).`);
  return body;
}
function wait(signal: AbortSignal) {
  return new Promise<void>((resolve,reject) => {
    if (signal.aborted) { reject(new DOMException('Detached','AbortError')); return; }
    const abort = () => { clearTimeout(timer); reject(new DOMException('Detached','AbortError')); };
    const timer = setTimeout(() => { signal.removeEventListener('abort',abort);resolve(); }, 1500);
    signal.addEventListener('abort',abort,{once:true});
  });
}

/** A browser reload detaches; the next identical search resumes the saved job. */
export async function persistentAnalysis(base:string,parameters:Parameters,signal:AbortSignal,
 onProgress:(data:WindowDiagnostics)=>void):Promise<WindowSearchResponse> {
  let saved=read();
  if (!saved || saved.base!==base || JSON.stringify(saved.parameters)!==JSON.stringify(parameters)) {
    if (saved?.job_id) throw new Error('Resume or cancel your existing analysis before starting another.');
    const bytes=crypto.getRandomValues(new Uint8Array(32));
    saved={base,parameters,token:Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('')};
    save(saved);
  }
  const headers={Authorization:`Bearer ${saved.token}`,'Content-Type':'application/json'};
  if (!saved.job_id) {
    const created=await checked(await fetch(`${base}/analysis/jobs`,{
      method:'POST',headers,body:JSON.stringify(parameters),signal}));
    saved.job_id=created.job_id;save(saved);
  }
  while (!signal.aborted) {
    const response=await fetch(`${base}/analysis/jobs/${saved.job_id}`,{headers,signal});
    if (response.status===404) {sessionStorage.removeItem(storageKey);throw new Error('Saved analysis expired. Start a new search.');}
    const job=await checked(response);
    if (job.progress) onProgress({...job.progress,phase:job.progress.phase || job.status});
    if (job.status==='complete') {
      const result=validateWindowResponse(job.result);sessionStorage.removeItem(storageKey);return result;
    }
    if (job.status==='failed' || job.status==='cancelled') {
      sessionStorage.removeItem(storageKey);throw new Error(job.error || 'Analysis cancelled.');
    }
    await wait(signal);
  }
  throw new DOMException('Detached','AbortError');
}

export async function cancelPersistentAnalysis(base:string) {
  const saved=read();
  if (saved?.base!==base) return;
  if (!saved.job_id) {
    // Retry the idempotent create to recover an ID lost in a network failure.
    const created=await checked(await fetch(`${base}/analysis/jobs`,{method:'POST',
      headers:{Authorization:`Bearer ${saved.token}`,'Content-Type':'application/json'},body:JSON.stringify(saved.parameters)}));
    saved.job_id=created.job_id;
  }
  const response=await fetch(`${base}/analysis/jobs/${saved.job_id}`,{method:'DELETE',headers:{Authorization:`Bearer ${saved.token}`}});
  if (!response.ok && response.status!==404) throw new Error('Cancellation could not be confirmed.');
  sessionStorage.removeItem(storageKey);
}
