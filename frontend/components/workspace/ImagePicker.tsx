"use client";

import * as React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Check, Upload, ImageOff } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { ApiError, api } from "@/lib/api";
import { useAssets } from "@/lib/hooks";
import { cn } from "@/lib/utils";

interface ImagePickerProps {
  value: string | null;
  onChange: (assetId: string | null) => void;
}

export function ImagePicker({ value, onChange }: ImagePickerProps) {
  const { data, isLoading } = useAssets({ type: "image" });
  const fileInputRef = React.useRef<HTMLInputElement>(null);
  const qc = useQueryClient();

  const upload = useMutation({
    mutationFn: (file: File) => api.assets.upload(file),
    onSuccess: (asset) => {
      qc.invalidateQueries({ queryKey: ["assets"] });
      qc.invalidateQueries({ queryKey: ["storage"] });
      onChange(asset.id);
      toast.success("Image uploaded");
    },
    onError: (err) => {
      const msg =
        err instanceof ApiError ? err.message : "Failed to upload image";
      toast.error(msg);
    },
  });

  const onPick = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (f) upload.mutate(f);
    e.target.value = "";
  };

  const items = data?.items ?? [];

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium">Pick a starting image</span>
        <Button
          type="button"
          variant="outline"
          size="sm"
          onClick={() => fileInputRef.current?.click()}
          disabled={upload.isPending}
        >
          <Upload className="h-3.5 w-3.5 mr-1.5" />
          {upload.isPending ? "Uploading…" : "Upload"}
        </Button>
        <input
          ref={fileInputRef}
          type="file"
          accept="image/png,image/jpeg,image/webp,image/gif"
          className="hidden"
          onChange={onPick}
        />
      </div>

      {isLoading ? (
        <div className="text-xs text-muted-foreground">Loading images…</div>
      ) : items.length === 0 ? (
        <div className="border border-dashed rounded-md p-6 text-xs text-muted-foreground flex flex-col items-center gap-2">
          <ImageOff className="h-4 w-4" />
          No images yet. Upload one or generate an image first.
        </div>
      ) : (
        <div className="grid grid-cols-3 sm:grid-cols-4 gap-2 max-h-64 overflow-y-auto pr-1">
          {items.map((asset) => {
            const selected = asset.id === value;
            return (
              <button
                key={asset.id}
                type="button"
                onClick={() => onChange(selected ? null : asset.id)}
                className={cn(
                  "relative aspect-square rounded-md overflow-hidden border transition-all",
                  selected
                    ? "ring-2 ring-primary border-primary"
                    : "hover:ring-1 hover:ring-primary/50",
                )}
              >
                <img
                  src={asset.url}
                  alt=""
                  className="absolute inset-0 w-full h-full object-cover"
                />
                <span className="absolute bottom-1 left-1">
                  <Badge variant={asset.source === "uploaded" ? "secondary" : "accent"}>
                    {asset.source === "uploaded" ? "Uploaded" : "Generated"}
                  </Badge>
                </span>
                {selected && (
                  <span className="absolute top-1 right-1 h-5 w-5 rounded-full bg-primary text-primary-foreground grid place-items-center">
                    <Check className="h-3 w-3" />
                  </span>
                )}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
