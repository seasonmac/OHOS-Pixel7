// Pixel 7 portrait DevProbe at panel level 2521 only. Coordinates are percentages
// of the content area. Do not apply this calibration to arbitrary app layouts.
const X: number[] = [0, 42, 45, 47, 48, 49, 50, 52, 55, 100]
const Y: number[] = [0, 1, 2, 3, 4, 5, 6, 7, 8, 100]
const X_LUX: number[] = [0, 1.67, 7.87, 28.78, 45.59, 64.72, 79.38, 89.84, 93.62, 96]
const Y_LUX: number[] = [0, 0.27, 1.44, 6.91, 29.14, 67.89, 88.10, 93.69, 94.80, 96]

function fraction(value: number, knots: number[], response: number[]): number {
  for (let i = 1; i < knots.length; i++) {
    if (value <= knots[i]) {
      let w = (value - knots[i - 1]) / (knots[i] - knots[i - 1])
      return (response[i - 1] + w * (response[i] - response[i - 1])) / 96
    }
  }
  return 1
}

export class LightRect {
  x: number
  y: number
  width: number
  height: number

  constructor(x: number, y: number, width: number, height: number) {
    this.x = x
    this.y = y
    this.width = width
    this.height = height
  }

  bias(inverse: boolean): number {
    const fx = fraction(this.x + this.width, X, X_LUX) - fraction(this.x, X, X_LUX)
    const fy = fraction(this.y + this.height, Y, Y_LUX) - fraction(this.y, Y, Y_LUX)
    const area = this.width * this.height / 10000
    const white = inverse ? 1 - area : area
    return (inverse ? 1 - fx * fy : fx * fy) * (96 - 6.5 * white)
  }
}

export const RECTANGLES: LightRect[] = [
  new LightRect(44, 2, 8, 5), new LightRect(46, 3, 4, 3),
  new LightRect(47.5, 4, 2, 2), new LightRect(42, 1, 6.5, 3.5),
  new LightRect(48.5, 4.5, 6, 4), new LightRect(45.5, 0, 3, 9),
  new LightRect(25, 3.5, 50, 1.5), new LightRect(0, 0, 30, 50)
]
