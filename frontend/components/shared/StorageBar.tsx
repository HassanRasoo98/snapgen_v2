"use client";

import { HardDrive } from "lucide-react";
import { Progress } from "@/components/ui/progress";
import {
  Tooltip,
  TooltipContent,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { useStorage } from "@/lib/hooks";
import { cn, formatBytes } from "@/lib/utils";

export function StorageBar() {
  const { data } = useStorage();
  const used = data?.used_bytes ?? 0;
  const total = data?.total_bytes ?? 0;
  const percent = data?.percent ?? 0;
  const tone =
    percent >= 95
      ? "bg-destructive"
      : percent >= 80
        ? "bg-amber-500"
        : "bg-primary";

  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <div className="hidden sm:flex items-center gap-3 rounded-md border px-3 py-1.5 text-xs">
          <HardDrive className="h-3.5 w-3.5 text-muted-foreground" />
          <div className="flex flex-col gap-1 w-32">
            <div className="flex justify-between text-[11px] text-muted-foreground">
              <span>{formatBytes(used)}</span>
              <span>{formatBytes(total)}</span>
            </div>
            <Progress
              value={Math.min(100, percent)}
              className="h-1.5"
              indicatorClassName={cn(tone)}
            />
          </div>
        </div>
      </TooltipTrigger>
      <TooltipContent>
        {percent.toFixed(1)}% used. {formatBytes(total - used)} free.
        {percent >= 80 && (
          <div className="mt-1 text-amber-500">
            Storage is filling up. Delete content or ask the admin to raise the limit.
          </div>
        )}
      </TooltipContent>
    </Tooltip>
  );
}
