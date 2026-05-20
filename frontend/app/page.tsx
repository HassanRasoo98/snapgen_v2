"use client";

import { Image as ImageIcon, Film } from "lucide-react";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ImageForm } from "@/components/workspace/ImageForm";
import { VideoForm } from "@/components/workspace/VideoForm";

export default function WorkspacePage() {
  return (
    <div className="container py-8 space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">Workspace</h1>
        <p className="text-sm text-muted-foreground">
          Describe what you want and SnapGen will create it. Outputs are saved automatically to your gallery.
        </p>
      </div>

      <Tabs defaultValue="image" className="space-y-6">
        <TabsList>
          <TabsTrigger value="image" className="gap-1.5">
            <ImageIcon className="h-3.5 w-3.5" /> Image
          </TabsTrigger>
          <TabsTrigger value="video" className="gap-1.5">
            <Film className="h-3.5 w-3.5" /> Video
          </TabsTrigger>
        </TabsList>
        <TabsContent value="image">
          <ImageForm />
        </TabsContent>
        <TabsContent value="video">
          <VideoForm />
        </TabsContent>
      </Tabs>
    </div>
  );
}
