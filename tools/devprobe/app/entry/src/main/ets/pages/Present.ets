@Entry
@Component
struct Present {
  build() {
    Column() {
      XComponent({ id: 'vkSurface', type: XComponentType.SURFACE, libraryname: 'present' })
        .width('100%').height('100%')
    }.width('100%').height('100%').backgroundColor('#303030')
  }
}
