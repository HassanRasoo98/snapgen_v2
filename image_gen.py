# %% [markdown]
# # Still Image Generation

# %%
from google import genai
from dotenv import load_dotenv
import os

load_dotenv()

# %%
# To run this code you need to install the following dependencies:
# pip install google-genai

import mimetypes
import os
from google import genai
from google.genai import types


def save_binary_file(file_name, data):
    f = open(file_name, "wb")
    f.write(data)
    f.close()
    print(f"File saved to to: {file_name}")


def generate(scene_number, scene):
    client = genai.Client(
        api_key=os.environ.get("GEMINI_API_KEY"),
    )

    model = "gemini-3-pro-image-preview"
    contents = [
        types.Content(
            role="user",
            parts=[
                types.Part.from_text(text=scene),
            ],
        ),
    ]
    generate_content_config = types.GenerateContentConfig(
        response_modalities=[
            "IMAGE",
            "TEXT",
        ],
    )

    os.makedirs(f"still_image_scenes/scene_{scene_number}", exist_ok=True)
    file_index = len(os.listdir(f"still_image_scenes/scene_{scene_number}"))
    for chunk in client.models.generate_content_stream(
        model=model,
        contents=contents,
        config=generate_content_config,
    ):
        if (
            chunk.parts is None
        ):
            continue
        if chunk.parts[0].inline_data and chunk.parts[0].inline_data.data:
            file_name = f"take_{file_index}"
            file_index += 1
            inline_data = chunk.parts[0].inline_data
            data_buffer = inline_data.data
            file_extension = mimetypes.guess_extension(inline_data.mime_type)
            save_binary_file(f"still_image_scenes/scene_{scene_number}/{file_name}{file_extension}", data_buffer)
        else:
            if text := chunk.text:
                print(text)

# %%
scene_number = 7

scene = """A clean brand end card, centered Donix Cloud logo 
with a glowing cloud and "D" icon in teal, 
tagline text "AI for Good. Impact That Lasts." 
in white below, dark navy gradient background, 
subtle teal particle light effects floating upward, 
minimal and premium feel, corporate tech brand style. 
Cinematic marketing photography, dark navy blue background, 
teal and cyan accent lighting, ultra-realistic, 4K, 
professional charity technology brand aesthetic --ar 16:9


"""

# %%
if __name__ == "__main__":
    generate(scene_number, scene)

# %%



