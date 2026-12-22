import { useEffect, useMemo, useState } from "react";
import { QueryClient, useQuery } from "@tanstack/react-query";
import { commitBody, dto, previewAddress, savedSource, workspaceClient, type Session, type Project } from "@/lib/api/workspace";

export function useWorkspace(session: Session | null, expire: () => void, previewOpen: boolean) {
  const [cache] = useState(() => new QueryClient({ defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } } }));
  const api = useMemo(() => workspaceClient(session?.access_token, expire), [session, expire]);
  const [project, setProject] = useState<Project | null>(null);
  const [runId, setRunId] = useState("");
  const [dispatchFailed, setDispatchFailed] = useState(false);
  const projectPath = "/projects/" + project?.id;
  const runPath = projectPath + "/runs/" + runId;
  const workspaces = useQuery({ queryKey: ["workspaces"], queryFn: () => api("/workspaces", dto.workspace.array()), enabled: !!session }, cache);
  const projects = useQuery({ queryKey: ["projects"], queryFn: () => api("/projects", dto.project.array()), enabled: !!session }, cache);
  const source = useQuery({ queryKey: ["source",project?.id,project?.snapshot_id], queryFn: () => savedSource(api,project!), enabled: !!project }, cache);
  const state = useQuery({ queryKey: ["run",runPath], queryFn: async () => {
    const value = await api(runPath,dto.run);
    if (value.run_id !== runId || value.project_id !== project?.id) throw new Error("Run mismatch.");
    return value;
  }, enabled: !!runId, refetchInterval: q => {
    const run = q.state.data;
    if (run && ["completed","failed","cancelled"].includes(run.status) && run.cancellation?.cleanup_status !== "pending") return false;
    return 2500;
  } }, cache);
  const run = state.data;
  const reviewing = run?.status === "awaiting_user_approval";
  const candidate = useQuery({ queryKey: ["candidate",runPath,run?.candidate_id,run?.source_hash], queryFn: async () => {
    const value = await api(projectPath + "/candidates/" + run!.candidate_id, dto.candidate);
    commitBody(run!, value);
    return value;
  }, enabled: reviewing && !!run.candidate_id, staleTime: Infinity }, cache);

  const events = useQuery({ queryKey: ["events",runPath], queryFn: async () => {
    const previous = cache.getQueryData<{ after: number; messages: string[] }>(["events",runPath]);
    const after = previous?.after ?? 0;
    const page = await api(runPath + "/events?after=" + after,dto.events);
    if (page.next_after < after || page.events.some(e => e.run_id !== runId || e.sequence <= after)) throw new Error("Invalid progress cursor.");
    return { after: page.next_after, messages: [...(previous?.messages ?? []), ...page.events.map(e => e.stage + " · " + e.message)].slice(-100) };
  }, enabled: !!run?.agent_available, refetchInterval: run && ["completed","failed","cancelled"].includes(run.status) ? false : 2500 }, cache);
  const previewAllowed = !!run?.candidate_id && !!run.source_hash && (reviewing || (run.status === "completed" && run.revision_id === project?.snapshot_id));
  const preview = useQuery({ queryKey: ["preview",runPath,run?.candidate_id], queryFn: async () => {
    const p = await api(runPath + "/preview/status",dto.preview);
    if (p.run_id !== runId || p.candidate_id !== run?.candidate_id || p.source_hash !== run?.source_hash) throw new Error("Preview binding changed.");
    return p;
  }, enabled: previewAllowed && previewOpen, refetchInterval: 3000 }, cache);
  const live = previewAllowed && previewOpen && !preview.error && preview.data?.status === "running";
  const url = useQuery({ queryKey: ["url",runPath,run?.candidate_id,preview.data?.expires_at], enabled: live,
    queryFn: async () => previewAddress((await api(runPath + "/preview/url",dto.url)).preview_url, location.origin,process.env.NEXT_PUBLIC_PLATFORM_API_BASE_URL || "/api/workspace"),
    refetchInterval: 60000, gcTime: 0 }, cache);

  // Only non-secret run identifiers survive a reload. Workspace reauthorizes every read.
  function pointer(id: string) { return "webx.run." + session!.user.id + "." + id; }
  async function open(id: string) {
    await api("/projects/" + id + "/reopen",dto.reopened,"POST");
    const head = await api("/projects/" + id,dto.project);
    let saved = "";
    try { saved = sessionStorage.getItem(pointer(id)) ?? ""; } catch {}
    setProject(head); setRunId(saved); setDispatchFailed(false);
  }
  async function start(p: Project, prompt: string) {
    if (prompt.trim().length < 10 || prompt.trim().length > 12000) throw new Error("Enter a prompt between 10 and 12,000 characters.");
    const result = await api("/projects/" + p.id + "/runs",dto.created,"POST",{ prompt: prompt.trim() },true);
    if (result.project_id !== p.id) throw new Error("Run project mismatch.");
    try { sessionStorage.setItem(pointer(p.id),result.run_id); } catch {}
    setRunId(result.run_id); setDispatchFailed(!result.dispatched);
  }
  async function command(kind: string, body?: unknown) {
    if (kind === "preview/start" && run?.status === "completed") await resume();
    const ack = await api(runPath + "/" + kind,dto.ack,"POST",body,true);
    if (ack.run_id !== runId || ack.status === "failed") throw new Error("Workspace could not apply this command.");
    await state.refetch();
    if (kind.startsWith("preview/")) await preview.refetch();
    return ack.status;
  }
  async function approve() {
    if (!run || !candidate.data) throw new Error("Inspect the candidate first.");
    const result = await api(projectPath + "/files",dto.commit,"PATCH",commitBody(run,candidate.data));
    if (result.project_id !== project?.id || result.source_hash !== candidate.data.source_hash) throw new Error("Revision receipt mismatch.");
    await state.refetch();
    setProject(await api(projectPath,dto.project));
    await projects.refetch();
  }
  async function resume() {
    await api(runPath + "/resume",dto.resumed,"POST");
    setDispatchFailed(false);
    await state.refetch();
  }
  useEffect(() => () => cache.clear(), [cache]);
  const files = useMemo(() => reviewing ? Object.fromEntries(candidate.data?.files.map(f => [f.path,f.content]) ?? []) : source.data ?? {}, [reviewing,candidate.data,source.data]);
  const error = workspaces.error ?? projects.error ?? state.error ?? source.error ?? (reviewing && candidate.error) ?? null;
  return { api, projects, workspaces, project, setProject, runId, setRunId, open, start, resume, dispatchFailed, run, reviewing, candidate: candidate.data,
    previewAllowed, preview: preview.data, url: live && !url.error ? url.data : undefined, events: events.data?.messages ?? [],
    error: error || (run?.agent_available && events.error) || (previewOpen && previewAllowed && (preview.error || (live && url.error))),
    refresh: () => cache.invalidateQueries(), files, command, approve };
}
