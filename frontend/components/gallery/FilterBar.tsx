"use client";

import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";

interface FilterBarProps {
  type: string;
  source: string;
  onTypeChange: (v: string) => void;
  onSourceChange: (v: string) => void;
  count: number;
}

export function FilterBar({
  type,
  source,
  onTypeChange,
  onSourceChange,
  count,
}: FilterBarProps) {
  return (
    <div className="flex flex-col sm:flex-row gap-3 sm:items-center sm:justify-between">
      <div className="flex flex-wrap gap-3">
        <Tabs value={type} onValueChange={onTypeChange}>
          <TabsList>
            <TabsTrigger value="all">All</TabsTrigger>
            <TabsTrigger value="image">Images</TabsTrigger>
            <TabsTrigger value="video">Videos</TabsTrigger>
          </TabsList>
        </Tabs>
        <Tabs value={source} onValueChange={onSourceChange}>
          <TabsList>
            <TabsTrigger value="all">Any source</TabsTrigger>
            <TabsTrigger value="generated">Generated</TabsTrigger>
            <TabsTrigger value="uploaded">Uploaded</TabsTrigger>
          </TabsList>
        </Tabs>
      </div>
      <div className="text-xs text-muted-foreground">
        {count} {count === 1 ? "item" : "items"}
      </div>
    </div>
  );
}
