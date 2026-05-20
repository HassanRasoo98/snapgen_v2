# %% [markdown]
# # Video Generation

# %%
from google import genai
from dotenv import load_dotenv
import os

load_dotenv()

# %%
# !pip install -U google-genai pillow

# %%
# !pip show google-genai

# %%
import time
import os
import base64
from google import genai
from google.genai import types

MODEL = "veo-3.1-generate-preview"

client = genai.Client(
    http_options={"api_version": "v1beta"},
    api_key=os.environ.get("GEMINI_API_KEY"),
)

video_config = types.GenerateVideosConfig(
    aspect_ratio="16:9",
    number_of_videos=1,
    duration_seconds=8,
    resolution="720p",
)

def generate(scene_number, scene, local_img_path):
    # Read image as base64 — gcs_uri is Vertex AI only, not supported in Gemini API
    with open(local_img_path, "rb") as f:
        image_bytes = base64.b64encode(f.read()).decode("utf-8")

    operation = client.models.generate_videos(
        model=MODEL,
        source=types.GenerateVideosSource(
            prompt=scene,
            image=types.Image(
                image_bytes=image_bytes,
                mime_type="image/jpeg",
            ),
        ),
        config=video_config,
    )

    while not operation.done:
        print("Video not ready yet. Checking again in 10 seconds...")
        time.sleep(10)
        operation = client.operations.get(operation)

    result = operation.result
    if not result:
        print("Error occurred while generating video.")
        return

    generated_videos = result.generated_videos
    if not generated_videos:
        print("No videos were generated.")
        return

    output_dir = f"video_scenes/scene_{scene_number}"
    os.makedirs(output_dir, exist_ok=True)
    file_index = len(os.listdir(output_dir))

    print(f"Generated {len(generated_videos)} video(s).")
    for n, generated_video in enumerate(generated_videos):
        output_path = f"{output_dir}/take_{file_index}_{n}.mp4"
        print(f"Downloading: {generated_video.video.uri}")
        client.files.download(file=generated_video.video)
        generated_video.video.save(output_path)
        print(f"Saved to {output_path}")

# %%
scene_number = 7

scene = """Logo fades in from center with a soft teal 
light bloom, tagline text appears word by 
word below with a gentle fade, teal particles 
float slowly upward across the frame, 
subtle slow zoom out revealing the full 
card, hold on final frame, 8 seconds

"""

local_img_path = "still_image_scenes/scene_7/take_0.jpg"  # path to your source frame

# %%
if __name__ == "__main__":
    generate(scene_number, scene, local_img_path)

# %%



