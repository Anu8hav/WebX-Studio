import WebxApp from "@/components/webx/WebxApp";

// WebX migration: the legacy ProjectsScreen is retained for future reuse, but the
// active route now serves the state-driven WebX flow during the migration window.
export default function ProjectsPage() {
  return <WebxApp />;
}
