"use client";

import * as React from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ImageOff, Loader2 } from "lucide-react";
import { ApiError, api } from "@/lib/api";
import { useAssets } from "@/lib/hooks";
import type { Asset } from "@/lib/types";
import { AssetCard } from "./AssetCard";
import { DeleteDialog } from "./DeleteDialog";
import { FilterBar } from "./FilterBar";
import { PreviewDialog } from "./PreviewDialog";

export function GalleryGrid() {
  const [type, setType] = React.useState("all");
  const [source, setSource] = React.useState("all");
  const [pendingDelete, setPendingDelete] = React.useState<Asset | null>(null);
  const [previewAsset, setPreviewAsset] = React.useState<Asset | null>(null);
  const qc = useQueryClient();

  const { data, isLoading } = useAssets({ type, source });
  const items = data?.items ?? [];

  const deleteMutation = useMutation({
    mutationFn: (asset: Asset) => api.assets.delete(asset.id),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["assets"] });
      qc.invalidateQueries({ queryKey: ["storage"] });
      toast.success("Deleted");
      setPendingDelete(null);
    },
    onError: (err) => {
      const msg = err instanceof ApiError ? err.message : "Failed to delete";
      toast.error(msg);
    },
  });

  return (
    <div className="space-y-5">
      <FilterBar
        type={type}
        source={source}
        onTypeChange={setType}
        onSourceChange={setSource}
        count={items.length}
      />

      {isLoading ? (
        <div className="grid place-items-center py-24 text-sm text-muted-foreground">
          <Loader2 className="h-5 w-5 animate-spin" />
        </div>
      ) : items.length === 0 ? (
        <div className="border border-dashed rounded-lg py-20 grid place-items-center text-center">
          <div className="space-y-1">
            <ImageOff className="h-6 w-6 mx-auto text-muted-foreground" />
            <div className="text-sm font-medium">No assets yet</div>
            <div className="text-xs text-muted-foreground max-w-xs">
              Generate something in the Workspace, or upload an image to get started.
            </div>
          </div>
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {items.map((asset) => (
            <AssetCard
              key={asset.id}
              asset={asset}
              onDelete={(a) => setPendingDelete(a)}
              onPreview={(a) => setPreviewAsset(a)}
            />
          ))}
        </div>
      )}

      <DeleteDialog
        open={!!pendingDelete}
        onOpenChange={(open) => !open && setPendingDelete(null)}
        onConfirm={() => pendingDelete && deleteMutation.mutate(pendingDelete)}
        isPending={deleteMutation.isPending}
      />
      <PreviewDialog
        asset={previewAsset}
        open={!!previewAsset}
        onOpenChange={(open) => !open && setPreviewAsset(null)}
      />
    </div>
  );
}
