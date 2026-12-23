/** Covers are shown at most 120x180, so this is sharp on any screen and small to send. */
const COVER_WIDTH = 480;
const COVER_HEIGHT = 720;
/** Profile pictures are round and at most 88px wide. */
const AVATAR_SIZE = 320;

/** Shrink a picture to fit a cover, keeping all of it. */
export function toCoverImage(file: Blob): Promise<Blob> {
  return redraw(file, ({ width, height }) => {
    const scale = Math.min(1, COVER_WIDTH / width, COVER_HEIGHT / height);
    return { x: 0, y: 0, width, height, scale };
  });
}

/** Cut the middle square out of a picture and shrink it. */
export function toAvatarImage(file: Blob): Promise<Blob> {
  return redraw(file, ({ width, height }) => {
    const side = Math.min(width, height);
    return {
      x: (width - side) / 2,
      y: (height - side) / 2,
      width: side,
      height: side,
      scale: Math.min(1, AVATAR_SIZE / side),
    };
  });
}

/** Which part of the picture to keep, and how much smaller to make it. */
interface Crop {
  x: number;
  y: number;
  width: number;
  height: number;
  scale: number;
}

/**
 * Save a picked picture again as a JPEG. Drawing it anew also drops what a phone hides in
 * its photos, like where they were taken. Rejects when the browser can't open the file as a
 * picture.
 */
async function redraw(file: Blob, crop: (bitmap: ImageBitmap) => Crop): Promise<Blob> {
  const bitmap = await createImageBitmap(file);
  try {
    const { x, y, width, height, scale } = crop(bitmap);
    const canvas = document.createElement('canvas');
    canvas.width = Math.max(1, Math.round(width * scale));
    canvas.height = Math.max(1, Math.round(height * scale));
    const context = canvas.getContext('2d');
    if (!context) throw new Error('No canvas');
    context.fillStyle = '#fff'; // JPEG has no transparency
    context.fillRect(0, 0, canvas.width, canvas.height);
    context.drawImage(bitmap, x, y, width, height, 0, 0, canvas.width, canvas.height);
    return await new Promise((resolve, reject) => {
      canvas.toBlob(
        (blob) => (blob ? resolve(blob) : reject(new Error('Could not save the picture'))),
        'image/jpeg',
        0.85,
      );
    });
  } finally {
    bitmap.close();
  }
}
