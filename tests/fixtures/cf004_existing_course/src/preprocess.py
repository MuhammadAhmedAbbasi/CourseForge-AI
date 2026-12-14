"""Synthetic preprocessing sample; inventory tests must never execute this file."""


def resize_image(image, output_size=(224, 224)):
    """Return the input unchanged; this fixture does not contain image processing."""
    return image, output_size
