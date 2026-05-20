import { Suspense } from "react";
import { Loader2 } from "lucide-react";
import ProjectDetail from "./ProjectDetail";

export default function ProjectDetailPage() {
  return (
    <Suspense
      fallback={
        <div className="container py-8">
          <div className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" />
            Loading project…
          </div>
        </div>
      }
    >
      <ProjectDetail />
    </Suspense>
  );
}
