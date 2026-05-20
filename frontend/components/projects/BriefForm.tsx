"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { api, ApiError } from "@/lib/api";
import type { VideoAspectRatio, VideoProvider } from "@/lib/types";
import { Button } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Loader2, Sparkles, Upload, X } from "lucide-react";
import { cn } from "@/lib/utils";

const COST_PER_SEC = 0.41;

export function BriefForm() {
  const router = useRouter();
  const qc = useQueryClient();

  const [prompt, setPrompt] = React.useState("");
  const [duration, setDuration] = React.useState(30);
  const [aspect, setAspect] = React.useState<VideoAspectRatio>("16:9");
  const [mode, setMode] = React.useState<"auto" | "manual">("auto");
  const [provider, setProvider] = React.useState<VideoProvider>("veo");
  const [showAdvanced, setShowAdvanced] = React.useState(false);
  const [infographic, setInfographic] = React.useState<{ id: string; name: string } | null>(null);
  const [uploading, setUploading] = React.useState(false);
  const infoRef = React.useRef<HTMLInputElement>(null);

  const create = useMutation({
    mutationFn: () =>
      api.projects.create({
        prompt,
        target_duration_seconds: duration,
        aspect_ratio: aspect,
        mode,
        preferred_provider: provider,
        infographic_asset_id: infographic?.id ?? null,
      }),
    onSuccess: (project) => {
      qc.invalidateQueries({ queryKey: ["projects"] });
      toast.success("Shot list generated");
      router.push(`/projects/detail/?id=${project.id}`);
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Failed to create project";
      toast.error(msg);
    },
  });

  const uploadInfographic = async (file: File) => {
    setUploading(true);
    try {
      const asset = await api.assets.upload(file);
      setInfographic({ id: asset.id, name: file.name });
      toast.success("Infographic uploaded");
    } catch (e) {
      toast.error(e instanceof ApiError ? e.message : "Upload failed");
    } finally {
      setUploading(false);
    }
  };

  const estCost = (duration * COST_PER_SEC).toFixed(2);

  return (
    <div className="space-y-6 max-w-2xl">
      {/* Prompt */}
      <div className="space-y-2">
        <Label htmlFor="prompt">Brief *</Label>
        <Textarea
          id="prompt"
          placeholder="Describe the video you want to create. E.g. 'A cinematic product launch for our new cloud platform targeting enterprise teams, emphasizing speed and reliability.'"
          rows={5}
          maxLength={4000}
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          className="resize-none"
        />
        <p className="text-xs text-muted-foreground text-right">{prompt.length}/4000</p>
      </div>

      {/* Duration slider */}
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <Label htmlFor="duration">Target duration</Label>
          <span className="text-sm font-semibold">{duration}s</span>
        </div>
        <input
          id="duration"
          type="range"
          min={8}
          max={60}
          step={1}
          value={duration}
          onChange={(e) => setDuration(Number(e.target.value))}
          className="w-full accent-primary"
        />
        <div className="flex justify-between text-xs text-muted-foreground">
          <span>8s (min)</span>
          <span className="text-muted-foreground">Est. ≤${estCost} USD</span>
          <span>60s (max)</span>
        </div>
      </div>

      {/* Aspect ratio */}
      <div className="space-y-2">
        <Label>Aspect ratio</Label>
        <div className="flex gap-2">
          {(["16:9", "9:16"] as const).map((ar) => (
            <button
              key={ar}
              type="button"
              onClick={() => setAspect(ar)}
              className={cn(
                "px-4 py-2 rounded-md border text-sm font-medium transition-colors",
                aspect === ar
                  ? "border-primary bg-primary/10 text-primary"
                  : "border-border text-muted-foreground hover:text-foreground hover:border-foreground/40",
              )}
            >
              {ar === "16:9" ? "Landscape (16:9)" : "Portrait (9:16)"}
            </button>
          ))}
        </div>
      </div>

      {/* Mode toggle */}
      <div className="space-y-2">
        <Label>Mode</Label>
        <div className="flex gap-2">
          {(["auto", "manual"] as const).map((m) => (
            <button
              key={m}
              type="button"
              onClick={() => setMode(m)}
              className={cn(
                "flex-1 px-4 py-2 rounded-md border text-sm font-medium transition-colors",
                mode === m
                  ? "border-primary bg-primary/10 text-primary"
                  : "border-border text-muted-foreground hover:text-foreground hover:border-foreground/40",
              )}
            >
              {m === "auto" ? "Auto (recommended)" : "Manual (review each stage)"}
            </button>
          ))}
        </div>
      </div>

      {/* Infographic upload */}
      <div className="space-y-2">
        <Label>Infographic / brand sheet (optional)</Label>
        <p className="text-xs text-muted-foreground">
          Upload a product infographic or brand style guide. The AI will extract claims, numbers,
          and brand colors to distribute across scenes.
        </p>
        {infographic ? (
          <div className="flex items-center gap-2 rounded-md border p-2">
            <span className="text-sm truncate flex-1">{infographic.name}</span>
            <Button
              type="button"
              size="icon"
              variant="ghost"
              className="h-7 w-7"
              onClick={() => setInfographic(null)}
            >
              <X className="h-3.5 w-3.5" />
            </Button>
          </div>
        ) : (
          <>
            <input
              ref={infoRef}
              type="file"
              accept="image/png,image/jpeg,image/webp"
              className="hidden"
              onChange={(e) => {
                const f = e.target.files?.[0];
                if (f) uploadInfographic(f);
                e.target.value = "";
              }}
            />
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={uploading}
              onClick={() => infoRef.current?.click()}
            >
              {uploading ? (
                <Loader2 className="h-3.5 w-3.5 mr-1.5 animate-spin" />
              ) : (
                <Upload className="h-3.5 w-3.5 mr-1.5" />
              )}
              Upload infographic
            </Button>
          </>
        )}
      </div>

      {/* Advanced disclosure */}
      <div>
        <button
          type="button"
          onClick={() => setShowAdvanced((v) => !v)}
          className="text-xs text-muted-foreground underline underline-offset-2"
        >
          {showAdvanced ? "Hide advanced" : "Advanced options"}
        </button>
        {showAdvanced && (
          <div className="mt-3 space-y-2">
            <Label>Preferred video provider</Label>
            <div className="flex gap-2">
              {(["veo", "runpod_wan_i2v"] as const).map((p) => (
                <button
                  key={p}
                  type="button"
                  onClick={() => setProvider(p)}
                  className={cn(
                    "px-4 py-2 rounded-md border text-sm font-medium transition-colors",
                    provider === p
                      ? "border-primary bg-primary/10 text-primary"
                      : "border-border text-muted-foreground hover:text-foreground hover:border-foreground/40",
                  )}
                >
                  {p === "veo" ? "Veo (recommended)" : "RunPod WAN"}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Submit */}
      <Button
        onClick={() => create.mutate()}
        disabled={create.isPending || prompt.trim().length === 0}
        size="lg"
      >
        {create.isPending ? (
          <Loader2 className="h-4 w-4 mr-2 animate-spin" />
        ) : (
          <Sparkles className="h-4 w-4 mr-2" />
        )}
        Generate shot list
      </Button>
    </div>
  );
}
