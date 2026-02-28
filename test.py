from pathlib import Path

from sam3_api import SAM3SegmentationAPI


def save_and_print(api, results, image_path, output_stem, prompt_type, prompt_data):
    saved_items = api.save_annotations(
        results=results,
        source=image_path,
        default_label="object",
        output_stem=output_stem,
        meta={"prompt_type": prompt_type, "prompt_data": prompt_data},
    )
    for item in saved_items:
        print(f"Saved bbox xml: {item.xml_path}")
        print(f"Saved segmentation json: {item.json_path}")
        print(f"Instances: {item.num_instances}")


def main():
    project_dir = Path(__file__).resolve().parent
    model_path = project_dir / "models" / "sam3.pt"
    image_path = project_dir / "Snipaste_2026-02-27_18-20-31.png"
    output_dir = project_dir / "annotations"

    api = SAM3SegmentationAPI(
        model_path=model_path,
        output_dir=output_dir,
        conf=0.25,
        half=True,
        save_visualization=True,
    )

    # Single point prompt - segments object at specific location
    single_point = [900, 370]
    single_labels = [1]
    results = api.predict_by_points(source=image_path, points=single_point, labels=single_labels)
    # results[0].show()
    save_and_print(
        api=api,
        results=results,
        image_path=image_path,
        output_stem=f"{image_path.stem}_point_single",
        prompt_type="points",
        prompt_data={"points": [single_point], "labels": single_labels},
    )

    # Multiple points - segments single object with multiple point hints
    multi_points = [[400, 370], [900, 370]]
    multi_labels = [1, 1]
    results = api.predict_by_points(source=image_path, points=multi_points, labels=multi_labels)
    save_and_print(
        api=api,
        results=results,
        image_path=image_path,
        output_stem=f"{image_path.stem}_point_multi",
        prompt_type="points",
        prompt_data={"points": multi_points, "labels": multi_labels},
    )

    # Box prompt - segments object within bounding box
    one_box = [100, 150, 300, 400]
    results = api.predict_by_bboxes(source=image_path, bboxes=one_box)
    save_and_print(
        api=api,
        results=results,
        image_path=image_path,
        output_stem=f"{image_path.stem}_box_single",
        prompt_type="bboxes",
        prompt_data={"bboxes": [one_box]},
    )


if __name__ == "__main__":
    main()
