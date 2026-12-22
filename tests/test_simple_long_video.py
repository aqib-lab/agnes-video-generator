"""Tests for segmented 30/40/50-second simple-video generation."""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from core.compositor.concatenator import VideoConcatenator
from core.pipelines.simple_video import SimpleVideoPipeline
from models.task import SimpleVideoTask, VideoMode


class _VideoOutput:
    async def save(self, path):
        Path(path).write_bytes(b"segment")


@pytest.mark.parametrize(("duration", "segment_count"), [(30, 3), (40, 4), (50, 5)])
def test_long_video_generates_ten_second_segments_and_joins(
    tmp_path, monkeypatch, duration, segment_count,
):
    pipeline = SimpleVideoPipeline(api_key="test", task_id="long-test", dir_name="long-test")
    pipeline.task_manager = SimpleNamespace(task_dir=str(tmp_path), update_state=Mock())
    pipeline._state = SimpleVideoTask(
        task_id="long-test",
        prompt="A bird flying over a mountain",
        mode=VideoMode.T2V,
        duration=duration,
        long_video=True,
        video_width=1280,
        video_height=720,
        video_size="720P",
    )
    pipeline._save_task_json = lambda *_args: None
    emitted = []

    async def emit(*args, **kwargs):
        emitted.append(args)

    async def submit_video(**kwargs):
        submitted.append(kwargs)
        return f"video-{len(submitted)}"

    async def wait_for_video(video_id):
        waited.append(video_id)
        return _VideoOutput()

    submitted = []
    waited = []
    pipeline._emit = emit
    pipeline.video_api.submit_video = submit_video
    pipeline.video_api.wait_for_video = wait_for_video
    concat_args = {}

    def concat_videos(paths, output_path):
        concat_args["paths"] = paths
        concat_args["output_path"] = output_path
        Path(output_path).write_bytes(b"joined")
        return output_path

    monkeypatch.setattr(VideoConcatenator, "concat_videos", concat_videos)

    output = asyncio.run(
        pipeline._generate_long_video(str(tmp_path / "final_video.mp4")),
    )

    assert len(submitted) == segment_count
    assert all(call["duration"] == 10 for call in submitted)
    assert all(call["width"] == 1280 for call in submitted)
    assert all(call["height"] == 720 for call in submitted)
    assert all(call["video_size"] == "720P" for call in submitted)
    assert len(waited) == segment_count
    assert pipeline._state.segment_video_ids == [
        f"video-{index}" for index in range(1, segment_count + 1)
    ]
    assert len(concat_args["paths"]) == segment_count
    assert output == str(tmp_path / "final_video.mp4")
    assert Path(output).read_bytes() == b"joined"


def test_long_video_resumes_saved_segment_id(tmp_path, monkeypatch):
    pipeline = SimpleVideoPipeline(api_key="test", task_id="long-test", dir_name="long-test")
    pipeline.task_manager = SimpleNamespace(task_dir=str(tmp_path), update_state=Mock())
    pipeline._state = SimpleVideoTask(
        task_id="long-test",
        prompt="A bird flying over a mountain",
        mode=VideoMode.T2V,
        duration=30,
        long_video=True,
        segment_video_ids=["saved-video-id"],
    )
    pipeline._save_task_json = lambda *_args: None
    submitted = []
    waited = []

    async def submit_video(**kwargs):
        submitted.append(kwargs)
        return f"new-video-{len(submitted)}"

    async def wait_for_video(video_id):
        waited.append(video_id)
        return _VideoOutput()

    pipeline.video_api.submit_video = submit_video
    pipeline.video_api.wait_for_video = wait_for_video

    def concat_videos(paths, output_path):
        Path(output_path).write_bytes(b"joined")
        return output_path

    monkeypatch.setattr(VideoConcatenator, "concat_videos", concat_videos)
    asyncio.run(pipeline._generate_long_video(str(tmp_path / "final_video.mp4")))

    assert waited[0] == "saved-video-id"
    assert len(submitted) == 2
