// For macOS hosts where the NDK's prebuilt shader tools cannot start.
#include <spirv-tools/libspirv.hpp>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <vector>

int main(int argc, char **argv)
{
    if (argc != 4 || std::string(argv[2]) != "-o") return 2;
    spvtools::SpirvTools tools(SPV_ENV_VULKAN_1_0);
    tools.SetMessageConsumer([](auto, auto, auto, auto msg) { std::cerr << msg << '\n'; });
    std::ifstream in(argv[1]);
    if (!in) return 2;
    std::string text((std::istreambuf_iterator<char>(in)), {});
    std::vector<uint32_t> data;
    if (!tools.Assemble(text, &data) || !tools.Validate(data)) return 1;
    std::ofstream out(argv[3], std::ios::binary);
    out.write(reinterpret_cast<const char *>(data.data()), data.size() * sizeof(uint32_t));
    out.close();
    return !out;
}
