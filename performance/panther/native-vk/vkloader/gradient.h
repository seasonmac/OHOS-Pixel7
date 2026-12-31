// Draw into the same imported image as the clear tests. Resources live
// through queue completion. No surface, display plane or swapchain involved.
typedef struct {
  VkRenderPass pass;
  VkShaderModule shaders[2];
  VkPipelineLayout layout;
  VkPipeline pipeline;
  VkImageView view;
  VkFramebuffer fb;
} Gradient;

static int draw_gradient(VkDevice d, VkCommandBuffer cmd, VkImage img,
                         VkFormat format, VkExtent2D size, Gradient *g)
{
  VkAttachmentDescription color = {
      .format = format,
      .samples = VK_SAMPLE_COUNT_1_BIT,
      .loadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE,
      .storeOp = VK_ATTACHMENT_STORE_OP_STORE,
      .stencilLoadOp = VK_ATTACHMENT_LOAD_OP_DONT_CARE,
      .stencilStoreOp = VK_ATTACHMENT_STORE_OP_DONT_CARE,
      .finalLayout = VK_IMAGE_LAYOUT_GENERAL};
  VkAttachmentReference ref = {0, VK_IMAGE_LAYOUT_COLOR_ATTACHMENT_OPTIMAL};
  VkSubpassDescription sub = {.pipelineBindPoint =
                                  VK_PIPELINE_BIND_POINT_GRAPHICS,
                              .colorAttachmentCount = 1,
                              .pColorAttachments = &ref};
  VkSubpassDependency dep = {
      .srcSubpass = VK_SUBPASS_EXTERNAL,
      .srcStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
      .dstStageMask = VK_PIPELINE_STAGE_COLOR_ATTACHMENT_OUTPUT_BIT,
      .dstAccessMask = VK_ACCESS_COLOR_ATTACHMENT_WRITE_BIT};
  VkRenderPassCreateInfo pi = {S(RENDER_PASS_CREATE_INFO), .attachmentCount = 1,
                               .pAttachments = &color,     .subpassCount = 1,
                               .pSubpasses = &sub,         .dependencyCount = 1,
                               .pDependencies = &dep};
  OK(PROC(d, CreateRenderPass)(d, &pi, NULL, &g->pass));
  VkImageViewCreateInfo vi = {
      S(IMAGE_VIEW_CREATE_INFO), .image = img,
      .viewType = VK_IMAGE_VIEW_TYPE_2D, .format = format,
      .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}};
  OK(PROC(d, CreateImageView)(d, &vi, NULL, &g->view));
  VkFramebufferCreateInfo fi = {S(FRAMEBUFFER_CREATE_INFO),
                                .renderPass = g->pass,
                                .attachmentCount = 1,
                                .pAttachments = &g->view,
                                .width = size.width,
                                .height = size.height,
                                .layers = 1};
  OK(PROC(d, CreateFramebuffer)(d, &fi, NULL, &g->fb));
  static const uint32_t vert[] =
#include "vert.inc"
      ;
  static const uint32_t frag[] =
#include "frag.inc"
      ;
  VkPipelineShaderStageCreateInfo stages[2];
  for (int i = 0; i < 2; i++) {
    VkShaderModuleCreateInfo sh = {S(SHADER_MODULE_CREATE_INFO),
                                   .codeSize = i ? sizeof frag : sizeof vert,
                                   .pCode = i ? frag : vert};
    OK(PROC(d, CreateShaderModule)(d, &sh, NULL, &g->shaders[i]));
    stages[i] = (VkPipelineShaderStageCreateInfo){
        S(PIPELINE_SHADER_STAGE_CREATE_INFO),
        .stage = i ? VK_SHADER_STAGE_FRAGMENT_BIT : VK_SHADER_STAGE_VERTEX_BIT,
        .module = g->shaders[i], .pName = "main"};
  }
  VkPushConstantRange range = {VK_SHADER_STAGE_FRAGMENT_BIT, 0, 16};
  VkPipelineLayoutCreateInfo li = {S(PIPELINE_LAYOUT_CREATE_INFO),
                                   .pushConstantRangeCount = 1,
                                   .pPushConstantRanges = &range};
  OK(PROC(d, CreatePipelineLayout)(d, &li, NULL, &g->layout));
  VkPipelineVertexInputStateCreateInfo vertex = {
      S(PIPELINE_VERTEX_INPUT_STATE_CREATE_INFO)};
  VkPipelineInputAssemblyStateCreateInfo assembly = {
      S(PIPELINE_INPUT_ASSEMBLY_STATE_CREATE_INFO),
      .topology = VK_PRIMITIVE_TOPOLOGY_TRIANGLE_LIST};
  VkViewport vp = {0, 0, size.width, size.height, 0, 1};
  VkRect2D rect = {{0, 0}, size};
  VkPipelineViewportStateCreateInfo viewport = {
      S(PIPELINE_VIEWPORT_STATE_CREATE_INFO), .viewportCount = 1,
      .pViewports = &vp, .scissorCount = 1, .pScissors = &rect};
  VkPipelineRasterizationStateCreateInfo raster = {
      S(PIPELINE_RASTERIZATION_STATE_CREATE_INFO), .lineWidth = 1};
  VkPipelineMultisampleStateCreateInfo ms = {
      S(PIPELINE_MULTISAMPLE_STATE_CREATE_INFO),
      .rasterizationSamples = VK_SAMPLE_COUNT_1_BIT};
  VkPipelineColorBlendAttachmentState writeMask = {.colorWriteMask = 15};
  VkPipelineColorBlendStateCreateInfo blend = {
      S(PIPELINE_COLOR_BLEND_STATE_CREATE_INFO), .attachmentCount = 1,
      .pAttachments = &writeMask};
  VkGraphicsPipelineCreateInfo gp = {S(GRAPHICS_PIPELINE_CREATE_INFO),
                                     .stageCount = 2,
                                     .pStages = stages,
                                     .pVertexInputState = &vertex,
                                     .pInputAssemblyState = &assembly,
                                     .pViewportState = &viewport,
                                     .pRasterizationState = &raster,
                                     .pMultisampleState = &ms,
                                     .pColorBlendState = &blend,
                                     .layout = g->layout,
                                     .renderPass = g->pass};
  OK(PROC(d, CreateGraphicsPipelines)(d, 0, 1, &gp, NULL, &g->pipeline));
  uint32_t mask[4] = {255, 255, 255, 255};
  if (format == VK_FORMAT_R5G6B5_UNORM_PACK16) {
    mask[0] = mask[2] = 31;
    mask[1] = 63;
    mask[3] = 1;
  } else if (format == VK_FORMAT_A2B10G10R10_UNORM_PACK32) {
    mask[0] = mask[1] = mask[2] = 1023;
    mask[3] = 3;
  }
  VkRenderPassBeginInfo rp = {S(RENDER_PASS_BEGIN_INFO), .renderPass = g->pass,
                              .framebuffer = g->fb, .renderArea = rect};
  PROC(d, CmdBeginRenderPass)(cmd, &rp, VK_SUBPASS_CONTENTS_INLINE);
  PROC(d, CmdBindPipeline)(cmd, VK_PIPELINE_BIND_POINT_GRAPHICS, g->pipeline);
  PROC(d, CmdPushConstants)(cmd, g->layout, VK_SHADER_STAGE_FRAGMENT_BIT, 0, sizeof mask, mask);
  PROC(d, CmdDraw)(cmd, 3, 1, 0, 0);
  PROC(d, CmdEndRenderPass)(cmd);
  return 0;
}

static void release_gradient(VkDevice d, Gradient *g)
{
  PROC(d, DestroyPipeline)(d, g->pipeline, NULL);
  PROC(d, DestroyPipelineLayout)(d, g->layout, NULL);
  for (int i = 0; i < 2; ++i)
    PROC(d, DestroyShaderModule)(d, g->shaders[i], NULL);
  PROC(d, DestroyFramebuffer)(d, g->fb, NULL);
  PROC(d, DestroyImageView)(d, g->view, NULL);
  PROC(d, DestroyRenderPass)(d, g->pass, NULL);
}

static uint32_t packed_pixel(VkFormat format, uint32_t x, uint32_t y)
{
  uint32_t b = x ^ y, a = x + y;
  if (format == VK_FORMAT_R5G6B5_UNORM_PACK16)
    return ((x & 31) << 11) | ((y & 63) << 5) | (b & 31);
  if (format == VK_FORMAT_A2B10G10R10_UNORM_PACK32)
    return (x & 1023) | ((y & 1023) << 10) | ((b & 1023) << 20) | ((a & 3) << 30);
  return (x & 255) | ((y & 255) << 8) | ((b & 255) << 16) | ((a & 255) << 24);
}
