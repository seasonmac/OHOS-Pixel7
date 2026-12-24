@Entry
@Component
struct Present {
  @StorageProp('vkFormat') format: string = '37'

  build() {
    Column() {
      XComponent({ id: 'vkSurface' + this.format, type: XComponentType.SURFACE, libraryname: 'present' })
        .width('100%').height('100%')
    }.width('100%').height('100%').backgroundColor('#303030')
  }
}
