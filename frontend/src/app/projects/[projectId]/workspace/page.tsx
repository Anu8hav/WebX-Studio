import WebxApp from "@/components/webx/WebxApp";
import { Suspense } from "react";

async function Project({ params }: { params: Promise<{ projectId: string }> }) {
  return <WebxApp initialProject={(await params).projectId} />;
}

export default function ProjectPage(props: { params: Promise<{ projectId: string }> }) {
  return <Suspense fallback={<p>Loading project…</p>}><Project {...props} /></Suspense>;
}
