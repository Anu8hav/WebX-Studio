import WebxApp from "@/components/webx/WebxApp";

// WebX migration: the route contract is preserved while the legacy PlanScreen is
// temporarily disconnected. The WebX flow is state-driven and does not use this URL yet.
export default function PlanPage() {
  return <WebxApp />;
}
