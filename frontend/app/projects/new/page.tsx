"use client";

import { BriefForm } from "@/components/projects/BriefForm";

export default function NewProjectPage() {
  return (
    <div className="container py-8 space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">New project</h1>
        <p className="text-sm text-muted-foreground">
          Describe your marketing video. The AI will plan a multi-scene shot list and estimate the
          cost before any generation begins.
        </p>
      </div>
      <BriefForm />
    </div>
  );
}
