// One thread per crop pixel. Output one dark-pixel count per column, then row.
#include <cuda_runtime.h>
#include <iostream>
#include <vector>

__global__ void project(const unsigned char* pixels, int w, int h, int* sums) {
    int i = blockIdx.x * blockDim.x + threadIdx.x;
    if (i < w*h && pixels[i] < 128) {
        atomicAdd(sums + i%w, 1);
        atomicAdd(sums + w + i/w, 1);
    }
}

#define CHECK(op) do { cudaError_t err = (op); if (err != cudaSuccess) { \
    std::cerr << cudaGetErrorString(err) << '\n'; return 3; } } while (0)

int main() {
    int w,h;
    if (!(std::cin >> w >> h) || w<1 || h<1 || w>4096 || h>4096 || std::cin.get()!='\n') return 2;
    std::vector<unsigned char> pixels(w*h);
    if (!std::cin.read(reinterpret_cast<char*>(pixels.data()), w*h)) return 2;
    std::vector<int> sums(w+h);
    unsigned char* input;
    int* output;
    size_t bytes = sums.size()*sizeof(int);
    CHECK(cudaMalloc(&input,w*h));
    CHECK(cudaMalloc(&output,bytes));
    CHECK(cudaMemcpy(input,pixels.data(),w*h,cudaMemcpyHostToDevice));
    CHECK(cudaMemset(output,0,bytes));
    project<<<(w*h+255)/256,256>>>(input,w,h,output);
    CHECK(cudaGetLastError());
    CHECK(cudaMemcpy(sums.data(),output,bytes,cudaMemcpyDeviceToHost));
    CHECK(cudaFree(input));
    CHECK(cudaFree(output));
    for (int n : sums) std::cout << n << ' ';
    std::cout << '\n';
}
