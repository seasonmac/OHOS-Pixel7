// Only the synthetic display test uses window snapshots. No pixel data leaves
// the foreground app. Input coordinates are in the original 640x480 buffer.
import window from '@ohos.window'
import image from '@ohos.multimedia.image'
import common from '@ohos.app.ability.common'

export class SurfaceCheck {
  x: number = 0
  y: number = 0
  width: number = 960
  height: number = 1280
  best: number = 0
  transform: number = -1

  private match(pixels: Uint8Array, stride: number, flags: number, x: number, y: number,
    target: number): number {
    let u = x / 640
    let v = y / 480
    if ((flags & 1) !== 0) { u = 1 - u }
    if ((flags & 2) !== 0) { v = 1 - v }
    const px = this.x + Math.round(((flags & 4) !== 0 ? v : u) * this.width)
    const py = this.y + Math.round(((flags & 4) !== 0 ? u : v) * this.height)
    let matches = 0
    for (let dy = -4; dy <= 4; dy += 4) {
      for (let dx = -4; dx <= 4; dx += 4) {
        const off = stride * (py + dy) + (px + dx) * 4
        const lo = Math.min(pixels[off], pixels[off + 1], pixels[off + 2])
        const hi = Math.max(pixels[off], pixels[off + 1], pixels[off + 2])
        if (hi - lo < 15 && Math.abs((hi + lo) / 2 - target) <= 25) { matches++ }
      }
    }
    return matches >= 8 ? 1 : 0
  }

  async check(ctx: common.UIAbilityContext, side: number, frame: number): Promise<boolean> {
    const win = await window.getLastWindow(ctx)
    const map = await win.snapshot()
    try {
      const info = await map.getImageInfo()
      const stride = map.getBytesNumberPerRow()
      if (this.x < 0 || this.y < 0 || this.x + this.width > info.size.width + 1 ||
        this.y + this.height > info.size.height + 1 || stride < info.size.width * 4 ||
        (info.pixelFormat !== image.PixelMapFormat.RGBA_8888 &&
         info.pixelFormat !== image.PixelMapFormat.BGRA_8888)) { return false }
      const buffer = new ArrayBuffer(map.getPixelBytesNumber())
      await map.readPixelsToBuffer(buffer)
      const pixels = new Uint8Array(buffer)
      const bars: number[] = [40, 96, 160, 216]
      const center: number[] = [235, 16, 160, 90]
      for (let f = 0; f < 8; f++) {
        let score = 0
        for (let i = 0; i < 4; i++) {
          score += this.match(pixels, stride, f, 80 + 160 * i, 96, bars[side ? 3 - i : i])
          score += this.match(pixels, stride, f, 272 + 96 * (i % 2), i < 2 ? 192 : 288, center[i])
        }
        for (let i = 0; i < 8; i++) {
          score += this.match(pixels, stride, f, 180 + 40 * i, 372, i + 1 === frame ? 235 : 16)
        }
        if (score > this.best) { this.best = score; this.transform = f }
        if (score === 16) { return f === (side === 0 ? 6 : 7) }
      }
      return false
    } finally {
      await map.release()
    }
  }
}
