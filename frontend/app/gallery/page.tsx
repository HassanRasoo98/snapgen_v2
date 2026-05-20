"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ApiError, api } from "@/lib/api";
import { GalleryGrid } from "@/components/gallery/GalleryGrid";
import * as React from "react";

export default function GalleryPage() {
  const fileInputRef = React.useRef<HTMLInputElement>(null);
  const qc = useQueryClient();

  const upload = useMutation({
    mutationFn: (file: File) => api.assets.upload(file),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["assets"] });
      qc.invalidateQueries({ queryKey: ["storage"] });
      toast.success("Image uploaded");
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Upload failed";
      toast.error(msg);
    },
  });

  const onPick = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (f) upload.mutate(f);
    e.target.value = "";
  };

  return (
    <div className="container py-8 space-y-6">
      <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight">Gallery</h1>
          <p className="text-sm text-muted-foreground">
            Everything you generate or upload lives here. Click download to keep a copy.
          </p>
        </div>
        <div>
          <input
            ref={fileInputRef}
            type="file"
            accept="image/png,image/jpeg,image/webp,image/gif"
            className="hidden"
            onChange={onPick}
          />
          <Button
            onClick={() => fileInputRef.current?.click()}
            disabled={upload.isPending}
          >
            <Upload className="h-4 w-4 mr-2" />
            {upload.isPending ? "Uploading…" : "Upload image"}
          </Button>
        </div>
      </div>

      <GalleryGrid />
    </div>
  );
}
