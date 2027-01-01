using System;
using System.Runtime.InteropServices;
using Windows.AI.MachineLearning;

namespace Dice {
    static class CpuSession {
        // SDK windows.ai.machinelearning.native.h. Each small model has its
        // own thread pool. Avoid competing with the preview and other models.
        [ComImport, Guid("c71e953f-37b4-4564-8658-d8396866db0d"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface ILearningModelSessionOptionsNative {
            void SetIntraOpNumThreadsOverride(uint threads);
        }

        [ComImport, Guid("5da37a26-0526-414b-91e4-2a0fa3ddba40"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface ILearningModelSessionOptionsNative1 {
            void SetIntraOpThreadSpinning([MarshalAs(UnmanagedType.U1)] bool enabled);
        }

        internal static LearningModelSession Create(LearningModel model) {
            var device=new LearningModelDevice(LearningModelDeviceKind.Cpu);
            if(Windows.Foundation.Metadata.ApiInformation.IsApiContractPresent(
                    "Windows.AI.MachineLearning.MachineLearningContract",2)) {
                var options=new LearningModelSessionOptions();
                if((object)options is ILearningModelSessionOptionsNative pool) {
                    if((object)options is ILearningModelSessionOptionsNative1 spin) {
                        spin.SetIntraOpThreadSpinning(false);
                        pool.SetIntraOpNumThreadsOverride(2);
                    } else pool.SetIntraOpNumThreadsOverride(1);
                    return new LearningModelSession(model,device,options);
                }
            }
            return new LearningModelSession(model,device);
        }
    }
}
