import { Suspense } from "react";
import { WorkspaceScreen } from "@/components/workspace/workspace-screen";

export default function WorkspacePage() {
  return (
    <Suspense fallback={<main className="p-8 text-sm text-secondary">Loading workspace…</main>}>
      <WorkspaceScreen />
    </Suspense>
  );
}
