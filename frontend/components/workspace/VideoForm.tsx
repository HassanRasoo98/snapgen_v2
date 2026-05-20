"use client";

import * as React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Film, Sparkles, BarChart2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Label } from "@/components/ui/label";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ApiError, api } from "@/lib/api";
import type {
  RunpodWanVideoSize,
  VideoAspectRatio,
  VideoDuration,
  VideoMode,
  VideoProvider,
} from "@/lib/types";
import { JobStatusCard } from "./JobStatusCard";
import { ImagePicker } from "./ImagePicker";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

const PLACEHOLDER = `Logo fades in from center with a soft teal light bloom, tagline text appears word by word below with a gentle fade, teal particles float slowly upward, subtle slow zoom out, hold on final frame.`;
const VIDEO_PROMPT_MAX_CHARS = 4000;
const RUNPOD_NEGATIVE_MAX_CHARS = 4000;

export function VideoForm() {
  const [prompt, setPrompt] = React.useState("");
  const [videoProvider, setVideoProvider] = React.useState<VideoProvider>("veo");
  const [duration, setDuration] = React.useState<VideoDuration>(8);
  const [aspect, setAspect] = React.useState<VideoAspectRatio>("16:9");
  const [mode, setMode] = React.useState<VideoMode>("text");
  const [imageId, setImageId] = React.useState<string | null>(null);
  const [runpodSize, setRunpodSize] = React.useState<RunpodWanVideoSize>("720p");
  const [negativePrompt, setNegativePrompt] = React.useState("");
  const [audioUrl, setAudioUrl] = React.useState("");
  const [jobId, setJobId] = React.useState<string | null>(null);
  const [refineOpen, setRefineOpen] = React.useState(false);
  const [refineEditorText, setRefineEditorText] = React.useState("");
  const [refineIssues, setRefineIssues] = React.useState<string[]>([]);
  const [refineVoiceoverNote, setRefineVoiceoverNote] = React.useState<string | null>(null);
  const [refineSuggestedNegative, setRefineSuggestedNegative] = React.useState<string | null>(
    null,
  );
  const [applySuggestedNegative, setApplySuggestedNegative] = React.useState(false);
  const [refineScore, setRefineScore] = React.useState<number | null>(null);
  const [refineMinScore, setRefineMinScore] = React.useState<number | null>(null);
  const [refinePassed, setRefinePassed] = React.useState<boolean | null>(null);
  const [evalScore, setEvalScore] = React.useState<number | null>(null);
  const [evalMinScore, setEvalMinScore] = React.useState<number | null>(null);
  const [evalPassed, setEvalPassed] = React.useState<boolean | null>(null);
  const [evalIssues, setEvalIssues] = React.useState<string[]>([]);
  const [scorePromptSnapshot, setScorePromptSnapshot] = React.useState<string | null>(null);
  const qc = useQueryClient();

  React.useEffect(() => {
    if (videoProvider === "runpod_wan_i2v") {
      setMode("image");
      setDuration((d) =>
        [5, 10, 15].includes(d) ? d : 15,
      );
    } else {
      setDuration((d) => ([4, 6, 8].includes(d) ? d : 8));
    }
  }, [videoProvider]);

  const durationOptions =
    videoProvider === "veo" ? ([4, 6, 8] as const) : ([5, 10, 15] as const);

  const coachPayload = React.useCallback((): {
    prompt: string;
    duration: VideoDuration;
    mode: VideoMode;
    aspect_ratio: VideoAspectRatio;
    video_provider: VideoProvider;
    has_audio_url: boolean;
    image_asset_id?: string;
    runpod_video_size?: RunpodWanVideoSize;
  } => {
    const body = {
      prompt,
      duration,
      mode,
      aspect_ratio: aspect,
      video_provider: videoProvider,
      has_audio_url: Boolean(audioUrl.trim()),
    };
    if (imageId) return { ...body, image_asset_id: imageId, ...(videoProvider === "runpod_wan_i2v" ? { runpod_video_size: runpodSize } : {}) };
    if (videoProvider === "runpod_wan_i2v") return { ...body, runpod_video_size: runpodSize };
    return body;
  }, [
    prompt,
    duration,
    mode,
    aspect,
    videoProvider,
    audioUrl,
    imageId,
    runpodSize,
  ]);

  const refineMutation = useMutation({
    mutationFn: () => api.generate.refineVideoPrompt(coachPayload()),
    onSuccess: (data) => {
      setRefineEditorText(data.refined_prompt);
      setRefineIssues(data.issues ?? []);
      setRefineVoiceoverNote(data.voiceover_note ?? null);
      setRefineSuggestedNegative(data.suggested_negative_prompt ?? null);
      setRefineScore(data.score);
      setRefineMinScore(data.min_score);
      setRefinePassed(data.passed);
      setEvalScore(data.score);
      setEvalMinScore(data.min_score);
      setEvalPassed(data.passed);
      setEvalIssues(data.issues ?? []);
      setScorePromptSnapshot(prompt);
      setApplySuggestedNegative(false);
      setRefineOpen(true);
    },
    onError: (err) => {
      const msg =
        err instanceof ApiError
          ? err.message
          : err instanceof Error
            ? err.message
            : "Could not refine prompt";
      toast.error(msg);
    },
  });

  const scoreMutation = useMutation({
    mutationFn: () => api.generate.refineVideoPrompt(coachPayload()),
    onSuccess: (data) => {
      setEvalScore(data.score);
      setEvalMinScore(data.min_score);
      setEvalPassed(data.passed);
      setEvalIssues(data.issues ?? []);
      setScorePromptSnapshot(prompt);
      setRefineScore(data.score);
      setRefineMinScore(data.min_score);
      setRefinePassed(data.passed);
      toast.success(
        `Score ${data.score}/100 — minimum to generate: ${data.min_score}${data.passed ? " (pass)" : " (below minimum)"}`,
        {
          description:
            data.issues.length > 0 ? data.issues.slice(0, 3).join(" · ") : undefined,
        },
      );
    },
    onError: (err) => {
      const msg =
        err instanceof ApiError
          ? err.message
          : err instanceof Error
            ? err.message
            : "Could not score prompt";
      toast.error(msg);
    },
  });

  const applyRefinedPrompt = () => {
    setPrompt(refineEditorText.slice(0, VIDEO_PROMPT_MAX_CHARS));
    if (
      applySuggestedNegative &&
      videoProvider === "runpod_wan_i2v" &&
      refineSuggestedNegative?.trim()
    ) {
      setNegativePrompt(
        refineSuggestedNegative.trim().slice(0, RUNPOD_NEGATIVE_MAX_CHARS),
      );
    }
    setRefineOpen(false);
    toast.success("Prompt updated");
  };

  const mutation = useMutation({
    mutationFn: () =>
      api.generate.video({
        prompt,
        duration,
        mode,
        image_asset_id: mode === "image" ? imageId ?? undefined : undefined,
        aspect_ratio: aspect,
        video_provider: videoProvider,
        ...(videoProvider === "runpod_wan_i2v"
          ? {
              runpod_video_size: runpodSize,
              ...(negativePrompt.trim()
                ? { negative_prompt: negativePrompt.trim() }
                : {}),
              ...(audioUrl.trim() ? { audio: audioUrl.trim() } : {}),
            }
          : {}),
      }),
    onSuccess: (data) => setJobId(data.job_id),
    onError: (err) => {
      if (err instanceof ApiError && err.status === 422) {
        const root = err.detail as { detail?: Record<string, unknown> } | null;
        const inner = root?.detail;
        if (inner && typeof inner === "object") {
          const msg =
            typeof inner.message === "string"
              ? inner.message
              : "Prompt quality score is below the minimum required.";
          const issues = Array.isArray(inner.issues)
            ? inner.issues.filter((x): x is string => typeof x === "string")
            : [];
          const refined =
            typeof inner.refined_prompt === "string" ? inner.refined_prompt : "";
          const score = typeof inner.score === "number" ? inner.score : 0;
          const threshold =
            typeof inner.threshold === "number" ? inner.threshold : 0;
          setRefineEditorText(refined.slice(0, VIDEO_PROMPT_MAX_CHARS));
          setRefineIssues(issues);
          setRefineVoiceoverNote(null);
          setRefineSuggestedNegative(null);
          setRefineScore(score);
          setRefineMinScore(threshold);
          setRefinePassed(false);
          setApplySuggestedNegative(false);
          setRefineOpen(true);
          toast.error(msg, {
            description:
              issues.length > 0
                ? issues.slice(0, 4).join(" · ")
                : `Score ${score} is below ${threshold}.`,
          });
          return;
        }
      }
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
    toast.success("Video generated");
  }, [qc]);

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!prompt.trim()) {
      toast.error("Prompt cannot be empty");
      return;
    }
    if (mode === "image" && !imageId) {
      toast.error("Pick a starting image or upload one");
      return;
    }
    setJobId(null);
    mutation.mutate();
  };

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr,1fr]">
      <div className="min-w-0">
        <form onSubmit={submit} className="space-y-5">
        <div className="space-y-2">
          <Label>Model</Label>
          <Select
            value={videoProvider}
            onValueChange={(v) => setVideoProvider(v as VideoProvider)}
          >
            <SelectTrigger className="max-w-md">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="veo">Veo 3.1 (Gemini) — text or image</SelectItem>
              <SelectItem value="runpod_wan_i2v">
                WAN 2.6 i2v (RunPod) — image only, 720p / 1080p
              </SelectItem>
            </SelectContent>
          </Select>
          {videoProvider === "runpod_wan_i2v" && (
            <p className="text-xs text-muted-foreground max-w-md">
              Requires <code className="text-[0.8rem]">RUNPOD_API_KEY</code> on the server.
              Starting frame is sent as a data URL. Optional audio must be a public{" "}
              <code className="text-[0.8rem]">https://</code> MP3 (or other) URL.
            </p>
          )}
        </div>

        <div className="space-y-2">
          <Label>Mode</Label>
          <Tabs value={mode} onValueChange={(v) => setMode(v as VideoMode)}>
            <TabsList className="grid grid-cols-2 w-full max-w-sm">
              <TabsTrigger value="text" disabled={videoProvider === "runpod_wan_i2v"}>
                Text → Video
              </TabsTrigger>
              <TabsTrigger value="image">Image → Video</TabsTrigger>
            </TabsList>
          </Tabs>
        </div>

        <div className="grid grid-cols-2 gap-4">
          <div className="space-y-2">
            <Label>Duration</Label>
            <RadioGroup
              value={String(duration)}
              onValueChange={(v) => setDuration(Number(v) as VideoDuration)}
              className="flex flex-wrap gap-4"
            >
              {durationOptions.map((d) => (
                <label
                  key={d}
                  className="flex items-center gap-2 cursor-pointer text-sm"
                >
                  <RadioGroupItem value={String(d)} id={`dur-${d}`} />
                  {d}s
                </label>
              ))}
            </RadioGroup>
          </div>
          <div className="space-y-2">
            <Label>Aspect ratio</Label>
            <Select
              value={aspect}
              onValueChange={(v) => setAspect(v as VideoAspectRatio)}
            >
              <SelectTrigger>
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="16:9">16:9 — Landscape</SelectItem>
                <SelectItem value="9:16">9:16 — Portrait</SelectItem>
              </SelectContent>
            </Select>
          </div>
        </div>

        {videoProvider === "runpod_wan_i2v" && (
          <div className="space-y-4 rounded-lg border border-border p-4 max-w-xl">
            <div className="space-y-2">
              <Label>Output size (RunPod)</Label>
              <Select
                value={runpodSize}
                onValueChange={(v) => setRunpodSize(v as RunpodWanVideoSize)}
              >
                <SelectTrigger>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="720p">720p</SelectItem>
                  <SelectItem value="1080p">1080p</SelectItem>
                </SelectContent>
              </Select>
              <p className="text-xs text-muted-foreground">
                Est. cost (tracked in job): 720p 5s $0.50 · 10s $1.00 · 15s $1.50 · 1080p 5s
                $0.75 · 10s $1.50 · 15s $2.25 per request
              </p>
            </div>
            <div className="space-y-2">
              <Label htmlFor="video-negative">Negative prompt (optional)</Label>
              <Textarea
                id="video-negative"
                value={negativePrompt}
                onChange={(e) => setNegativePrompt(e.target.value)}
                placeholder="Things to avoid in the generation…"
                maxLength={RUNPOD_NEGATIVE_MAX_CHARS}
                rows={3}
                className="resize-y min-h-[72px]"
              />
              <div className="text-xs text-muted-foreground text-right">
                {negativePrompt.length}/{RUNPOD_NEGATIVE_MAX_CHARS}
              </div>
            </div>
            <div className="space-y-2">
              <Label htmlFor="video-audio-url">Audio URL (optional)</Label>
              <Input
                id="video-audio-url"
                type="url"
                inputMode="url"
                placeholder="https://example.com/track.mp3"
                value={audioUrl}
                onChange={(e) => setAudioUrl(e.target.value)}
                autoComplete="off"
              />
            </div>
          </div>
        )}

        {mode === "image" && (
          <div className="space-y-2">
            <ImagePicker value={imageId} onChange={setImageId} />
            {!imageId ? (
              <p className="text-xs text-amber-600 dark:text-amber-500 max-w-xl">
                Choose a starting image so scoring and generation can compare your prompt to the
                real frame (especially for WAN i2v).
              </p>
            ) : null}
          </div>
        )}

        <div className="space-y-2">
          <Label htmlFor="video-prompt">Prompt</Label>
          <Textarea
            id="video-prompt"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder={PLACEHOLDER}
            maxLength={VIDEO_PROMPT_MAX_CHARS}
            rows={6}
            className="resize-y min-h-[140px]"
          />
          <div className="text-xs text-muted-foreground text-right">
            {prompt.length}/{VIDEO_PROMPT_MAX_CHARS}
          </div>
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={
                !prompt.trim() || refineMutation.isPending || scoreMutation.isPending
              }
              onClick={() => refineMutation.mutate()}
            >
              <Sparkles className="h-3.5 w-3.5 mr-1.5" />
              {refineMutation.isPending ? "Improving…" : "Improve prompt"}
            </Button>
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={
                !prompt.trim() || refineMutation.isPending || scoreMutation.isPending
              }
              onClick={() => scoreMutation.mutate()}
            >
              <BarChart2 className="h-3.5 w-3.5 mr-1.5" />
              {scoreMutation.isPending ? "Scoring…" : "Score prompt"}
            </Button>
          </div>
          <p className="text-xs text-muted-foreground max-w-xl">
            Scoring uses your current model, duration, aspect ratio, RunPod output size (if WAN),
            optional audio flag, and selected image when provided. The coach checks whether the
            scene fits the clip length.
          </p>
          {evalScore != null && evalMinScore != null ? (
            <div
              className={`rounded-md border px-3 py-2 text-sm max-w-xl ${
                evalPassed === false
                  ? "border-amber-500/50 bg-amber-500/5"
                  : "border-border bg-muted/30"
              }`}
            >
              <div className="font-medium">
                Prompt score: {evalScore} / 100 — minimum to generate: {evalMinScore}
                {evalPassed === false ? " (below minimum)" : evalPassed === true ? " (pass)" : ""}
              </div>
              {scorePromptSnapshot !== null && scorePromptSnapshot !== prompt ? (
                <p className="text-xs text-muted-foreground mt-1">
                  Prompt text changed since this score — run Score again for an up-to-date
                  result.
                </p>
              ) : null}
              {evalIssues.length > 0 ? (
                <ul className="mt-2 list-disc pl-5 text-xs text-muted-foreground space-y-0.5">
                  {evalIssues.map((issue, i) => (
                    <li key={`ev-${i}-${issue.slice(0, 32)}`}>{issue}</li>
                  ))}
                </ul>
              ) : null}
            </div>
          ) : null}
        </div>

        <Button
          type="submit"
          disabled={mutation.isPending || !prompt.trim()}
          size="lg"
          className="w-full sm:w-auto"
        >
          <Film className="h-4 w-4 mr-2" />
          {mutation.isPending ? "Starting…" : "Generate video"}
        </Button>
        </form>

        <Dialog open={refineOpen} onOpenChange={setRefineOpen}>
          <DialogContent className="max-w-lg max-h-[90vh] overflow-y-auto">
          <DialogHeader>
            <DialogTitle>Suggested video prompt</DialogTitle>
            <DialogDescription>
              Review issues the coach found, edit the suggestion, then apply it to your form.
            </DialogDescription>
            {refineScore != null && refineMinScore != null ? (
              <p
                className={
                  refinePassed === false
                    ? "text-sm font-medium text-amber-600 dark:text-amber-500 pt-1"
                    : "text-sm font-medium text-muted-foreground pt-1"
                }
              >
                Quality score: {refineScore} / minimum {refineMinScore}
                {refinePassed === false ? " — below threshold for generation" : refinePassed === true ? " — OK to generate" : null}
              </p>
            ) : null}
          </DialogHeader>
            {refineIssues.length > 0 && (
              <div className="space-y-1">
                <Label className="text-amber-600 dark:text-amber-500">Issues</Label>
                <ul className="list-disc pl-5 text-sm text-muted-foreground space-y-0.5">
                  {refineIssues.map((issue, i) => (
                    <li key={`${i}-${issue.slice(0, 40)}`}>{issue}</li>
                  ))}
                </ul>
              </div>
            )}
            {refineVoiceoverNote ? (
              <p className="text-sm text-muted-foreground border-l-2 border-border pl-3">
                {refineVoiceoverNote}
              </p>
            ) : null}
            <div className="space-y-2">
              <Label htmlFor="refine-editor">Refined prompt</Label>
              <Textarea
                id="refine-editor"
                value={refineEditorText}
                onChange={(e) => setRefineEditorText(e.target.value)}
                rows={8}
                maxLength={VIDEO_PROMPT_MAX_CHARS}
                className="resize-y min-h-[160px] font-mono text-sm"
              />
              <div className="text-xs text-muted-foreground text-right">
                {refineEditorText.length}/{VIDEO_PROMPT_MAX_CHARS}
              </div>
            </div>
            {videoProvider === "runpod_wan_i2v" && refineSuggestedNegative?.trim() ? (
              <div className="flex items-start gap-2">
                <input
                  type="checkbox"
                  id="apply-neg"
                  checked={applySuggestedNegative}
                  onChange={(e) => setApplySuggestedNegative(e.target.checked)}
                  className="mt-1 h-4 w-4 rounded border border-input"
                />
                <label htmlFor="apply-neg" className="text-sm leading-snug cursor-pointer">
                  Also replace negative prompt with the coach&apos;s suggestion (optional)
                </label>
              </div>
            ) : null}
            <DialogFooter className="gap-2 sm:gap-0">
              <Button type="button" variant="outline" onClick={() => setRefineOpen(false)}>
                Dismiss
              </Button>
              <Button type="button" onClick={applyRefinedPrompt}>
                Use this prompt
              </Button>
            </DialogFooter>
          </DialogContent>
        </Dialog>
      </div>

      <div>
        {jobId ? (
          <JobStatusCard jobId={jobId} kind="video" onDone={handleJobDone} />
        ) : (
          <div className="border border-dashed rounded-lg h-full min-h-[260px] grid place-items-center text-sm text-muted-foreground p-6 text-center">
            <div>
              <div className="font-medium">Your generated video will appear here</div>
              <div className="text-xs mt-1">
                {videoProvider === "veo"
                  ? "Powered by Veo 3.1 · 720p · Saved automatically to your gallery"
                  : `Powered by WAN 2.6 i2v on RunPod · ${runpodSize} · Saved to your gallery`}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
