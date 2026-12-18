import { Suspense } from "react";
import { SiteHeader } from "@/components/layout/site-header";
import { PlanScreen } from "@/components/project/plan-screen";

export default function PlanPage() {
  return (
    <>
      <SiteHeader />
      <Suspense fallback={<main className="p-8 text-sm text-secondary">Loading plan…</main>}>
        <PlanScreen />
      </Suspense>
    </>
  );
}
