/** Width and height of a PNG, JPEG or GIF, read from its header; null for anything else. */
export function imageSize(bytes: Uint8Array): { width: number; height: number } | null {
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength)
  const sized = (width: number, height: number) =>
    width > 0 && height > 0 ? { width, height } : null

  if (bytes.length > 24 && view.getUint32(0) === 0x89504e47) {
    return sized(view.getUint32(16), view.getUint32(20))
  }
  if (bytes.length > 10 && view.getUint32(0) === 0x47494638) {
    return sized(view.getUint16(6, true), view.getUint16(8, true))
  }
  if (bytes.length > 4 && view.getUint16(0) === 0xffd8) {
    let at = 2
    while (at + 9 < bytes.length && bytes[at] === 0xff) {
      const marker = bytes[at + 1]
      // A start-of-frame marker holds the size; C4, C8 and CC are other things.
      if (marker >= 0xc0 && marker <= 0xcf && ![0xc4, 0xc8, 0xcc].includes(marker)) {
        return sized(view.getUint16(at + 7), view.getUint16(at + 5))
      }
      at += 2 + view.getUint16(at + 2)
    }
  }
  return null
}
