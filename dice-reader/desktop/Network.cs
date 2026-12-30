using System;
using System.IO;
using System.Linq;
using Windows.AI.MachineLearning;

namespace Dice {
    sealed class Network : IDisposable {
        readonly LearningModel model;
        readonly LearningModelSession session;
        readonly LearningModelBinding binding;
        readonly long[] shape;
        readonly string inputName,outputName;
        public Network(string path,int count=64,int channels=1,int side=24,string inputName="patches",string outputName="logits") {
            shape=new long[]{count,channels,side,side};
            this.inputName=inputName;
            this.outputName=outputName;
            model = LearningModel.LoadFromFilePath(Path.GetFullPath(path));
            session = new LearningModelSession(model, new LearningModelDevice(LearningModelDeviceKind.Cpu));
            binding = new LearningModelBinding(session);
        }

        public float[] Run(float[] pixels) {
            binding.Clear();
            using (var input = TensorFloat.CreateFromArray(shape,pixels)) {
                binding.Bind(inputName,input);
                using (var output = (TensorFloat)session.Evaluate(binding,"").Outputs[outputName])
                    return output.GetAsVectorView().ToArray();
            }
        }

        public void Dispose() { binding.Clear(); session.Dispose(); model.Dispose(); }
    }
}
