"use client";

import * as React from "react";
import type { ProjectDoc, SceneDoc } from "@/lib/types";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Button } from "@/components/ui/button";
import { Loader2, CheckCircle, X } from "lucide-react";
import { Badge } from "@/components/ui/badge";

interface CostGateProps {
  project: ProjectDoc;
  onApprove: () => void;
  onCancel: () => void;
  isApproving?: boolean;
}

export function CostGate({ project, onApprove, onCancel, isApproving }: CostGateProps) {
  const scenes = project.scenes || [];
  const totalDuration = scenes.reduce((s, sc) => s + sc.duration_seconds, 0);

  return (
    <div className="space-y-6">
      {/* Style anchor */}
      {project.brief.style_anchor && (
        <div className="rounded-md border bg-muted/30 p-3 text-sm">
          <span className="font-medium text-muted-foreground text-xs uppercase tracking-wide">
            Style anchor
          </span>
          <p className="mt-1">{project.brief.style_anchor}</p>
        </div>
      )}

      {/* Extracted info from infographic */}
      {project.extracted && (
        <div className="rounded-md border p-3 space-y-2 text-sm">
          <p className="text-xs font-medium text-muted-foreground uppercase tracking-wide">
            Extracted from infographic
          </p>
          {Array.isArray((project.extracted as any).claims) && (
            <div>
              <p className="text-xs font-medium">Claims</p>
              <ul className="list-disc pl-4 text-xs text-muted-foreground">
                {((project.extracted as any).claims as string[]).map((c, i) => (
                  <li key={i}>{c}</li>
                ))}
              </ul>
            </div>
          )}
        </div>
      )}

      {/* Shot list table */}
      <div>
        <h3 className="text-sm font-semibold mb-2">
          Shot list — {scenes.length} scenes · {totalDuration}s total
        </h3>
        <div className="rounded-md border overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-8">#</TableHead>
                <TableHead>Role</TableHead>
                <TableHead>Visual brief</TableHead>
                <TableHead>Text</TableHead>
                <TableHead>Provider</TableHead>
                <TableHead>Duration</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {scenes.map((s) => (
                <TableRow key={s.seq}>
                  <TableCell className="font-mono text-xs">{s.seq}</TableCell>
                  <TableCell>
                    <Badge variant="outline" className="text-[10px]">
                      {s.role}
                    </Badge>
                  </TableCell>
                  <TableCell className="max-w-[200px] text-xs text-muted-foreground truncate">
                    {s.visual_brief}
                  </TableCell>
                  <TableCell className="text-xs">{s.on_screen_text || "—"}</TableCell>
                  <TableCell className="text-xs font-mono">{s.provider}</TableCell>
                  <TableCell className="text-xs">{s.duration_seconds}s</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </div>

      {/* Cost estimate */}
      <div className="rounded-md border p-4 flex items-center justify-between bg-muted/20">
        <div>
          <p className="text-sm font-medium">Estimated cost</p>
          <p className="text-xs text-muted-foreground">
            Based on {scenes.length} scenes × provider pricing
          </p>
        </div>
        <p className="text-2xl font-bold">
          {project.estimated_cost != null
            ? `$${project.estimated_cost.toFixed(2)}`
            : "—"}{" "}
          <span className="text-sm font-normal text-muted-foreground">{project.currency}</span>
        </p>
      </div>

      {/* Actions */}
      <div className="flex gap-3">
        <Button onClick={onApprove} disabled={isApproving}>
          {isApproving ? (
            <Loader2 className="h-4 w-4 mr-2 animate-spin" />
          ) : (
            <CheckCircle className="h-4 w-4 mr-2" />
          )}
          Approve & start generation
        </Button>
        <Button variant="outline" onClick={onCancel} disabled={isApproving}>
          <X className="h-4 w-4 mr-2" />
          Cancel
        </Button>
      </div>
    </div>
  );
}
