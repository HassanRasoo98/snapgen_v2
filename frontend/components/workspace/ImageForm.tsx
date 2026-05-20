"use client";

import * as React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { ApiError, api } from "@/lib/api";
import type { ImageAspectRatio } from "@/lib/types";
import { JobStatusCard } from "./JobStatusCard";

const RATIOS: { value: ImageAspectRatio; label: string }[] = [
  { value: "16:9", label: "16:9 — Widescreen" },
  { value: "1:1", label: "1:1 — Square" },
  { value: "9:16", label: "9:16 — Portrait" },
  { value: "4:3", label: "4:3 — Standard" },
  { value: "3:4", label: "3:4 — Tall" },
];

const PLACEHOLDER = `A clean brand end card, centered Donix Cloud logo with a glowing cloud and "D" icon in teal, dark navy gradient background, subtle teal particle light effects floating upward, ultra-realistic 4K marketing photography…`;

export function ImageForm() {
  const [prompt, setPrompt] = React.useState("");
  const [aspect, setAspect] = React.useState<ImageAspectRatio>("16:9");
  const [jobId, setJobId] = React.useState<string | null>(null);
  const qc = useQueryClient();

  const mutation = useMutation({
    mutationFn: () => api.generate.image({ prompt, aspect_ratio: aspect }),
    onSuccess: (data) => {
      setJobId(data.job_id);
    },
    onError: (err) => {
      const msg =
        err instanceof ApiError
          ? err.message
          : err instanceof Error
            ? err.message
            : "Failed to start generation";
      toast.error(msg);
    },
  });

  const handleJobDone = React.useCallback(() => {
    qc.invalidateQueries({ queryKey: ["assets"] });
    qc.invalidateQueries({ queryKey: ["storage"] });
    toast.success("Image generated");
  }, [qc]);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!prompt.trim()) {
      toast.error("Prompt cannot be empty");
      return;
    }
    setJobId(null);
    mutation.mutate();
  };

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr,1fr]">
      <form onSubmit={submit} className="space-y-4">
        <div className="space-y-2">
          <Label htmlFor="image-prompt">Prompt</Label>
          <Textarea
            id="image-prompt"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder={PLACEHOLDER}
            rows={8}
            className="resize-y min-h-[180px]"
          />
        </div>

        <div className="space-y-2 max-w-xs">
          <Label>Aspect ratio</Label>
          <Select value={aspect} onValueChange={(v) => setAspect(v as ImageAspectRatio)}>
            <SelectTrigger>
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {RATIOS.map((r) => (
                <SelectItem key={r.value} value={r.value}>
                  {r.label}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>

        <Button
          type="submit"
          disabled={mutation.isPending || !prompt.trim()}
          size="lg"
          className="w-full sm:w-auto"
        >
          <Sparkles className="h-4 w-4 mr-2" />
          {mutation.isPending ? "Starting…" : "Generate image"}
        </Button>
      </form>

      <div>
        {jobId ? (
          <JobStatusCard jobId={jobId} kind="image" onDone={handleJobDone} />
        ) : (
          <div className="border border-dashed rounded-lg h-full min-h-[260px] grid place-items-center text-sm text-muted-foreground p-6 text-center">
            <div>
              <div className="font-medium">Your generated image will appear here</div>
              <div className="text-xs mt-1">
                Powered by Gemini 3 Pro Image · Saved automatically to your gallery
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
