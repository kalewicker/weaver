#import <Metal/Metal.h>

class GPU {
    id<MTLCommandQueue> queue;
    id<MTLComputePipelineState> pipeline;
    id<MTLBuffer> a, b;
public:
    GPU(int n) {
        auto device = MTLCreateSystemDefaultDevice();
        if (!device) throw 3;
        NSError* error = nil;
        auto library = [device newLibraryWithSource:[NSString stringWithUTF8String:shader]
                                           options:nil error:&error];
        if (!library) {
            fprintf(stderr, "%s\n", error.localizedDescription.UTF8String);
            throw 5;
        }
        auto kernel = [library newFunctionWithName:@"advance"];
        pipeline = [device newComputePipelineStateWithFunction:kernel error:&error];
        if (!pipeline) {
            fprintf(stderr, "%s\n", error.localizedDescription.UTF8String);
            throw 5;
        }
        queue = [device newCommandQueue];
        a = [device newBufferWithLength:n options:MTLResourceStorageModeShared];
        b = [device newBufferWithLength:n options:MTLResourceStorageModeShared];
        if (!queue || !a || !b) throw 5;
    }
    Byte* first() { return static_cast<Byte*>(a.contents); }
    Byte* second() { return static_cast<Byte*>(b.contents); }
    void run(Byte* old, Byte* next, int cases) {
        @autoreleasepool {
            auto commands = [queue commandBuffer];
            auto encoder = [commands computeCommandEncoder];
            if (!commands || !encoder || old == next) throw 5;
            [encoder setComputePipelineState:pipeline];
            [encoder setBuffer:(old == first() ? a : b) offset:0 atIndex:0];
            [encoder setBuffer:(next == first() ? a : b) offset:0 atIndex:1];
            [encoder dispatchThreadgroups:MTLSizeMake((width+7)/8, (height+7)/8, cases)
                     threadsPerThreadgroup:MTLSizeMake(8, 8, 1)];
            [encoder endEncoding];
            [commands commit];
            [commands waitUntilCompleted];
            if (commands.status != MTLCommandBufferStatusCompleted) throw 5;
        }
    }
};
