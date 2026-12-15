// Reads 16 kHz mono s16le on stdin. No microphone access and no recording files.
import Foundation
import AVFoundation
import Speech

enum VoiceError: Error { case format, conversion, noModel }

@main struct LocalSpeech {
    static func recognize() async throws {
        guard let locale = await SpeechTranscriber.installedLocales.first(where: {
            $0.identifier.replacingOccurrences(of: "-", with: "_") == "zh_CN"
        }) else { throw VoiceError.noModel }
        if CommandLine.arguments.contains("--check") { print("zh_CN"); return }
        let bytes = FileHandle.standardInput.readDataToEndOfFile()
        guard !bytes.isEmpty, bytes.count % 2 == 0, bytes.count <= 960_000 else { throw VoiceError.format }
        let transcriber = SpeechTranscriber(locale: locale, preset: .transcription)
        let analyzer = SpeechAnalyzer(modules: [transcriber])
        let count = AVAudioFrameCount(bytes.count / 2)
        guard let format = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: 16000,
                                          channels: 1, interleaved: false),
              let source = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: count),
              let target = await SpeechAnalyzer.bestAvailableAudioFormat(compatibleWith: [transcriber],
                                                                        considering: format)
        else { throw VoiceError.format }
        source.frameLength = count
        bytes.copyBytes(to: UnsafeMutableRawBufferPointer(start: source.int16ChannelData![0], count: bytes.count))
        let input: AVAudioPCMBuffer
        if target == format {
            input = source
        } else {
            guard let converter = AVAudioConverter(from: format, to: target),
                  let converted = AVAudioPCMBuffer(pcmFormat: target, frameCapacity:
                      AVAudioFrameCount(Double(count) * target.sampleRate / 16000 + 512))
            else { throw VoiceError.format }
            var error: NSError?
            var supplied = false
            let status = converter.convert(to: converted, error: &error) { _, result in
                if supplied { result.pointee = .endOfStream; return nil }
                supplied = true
                result.pointee = .haveData
                return source
            }
            guard status != .error, converted.frameLength > 0 else { throw VoiceError.conversion }
            input = converted
        }
        let (stream, continuation) = AsyncStream<AnalyzerInput>.makeStream()
        continuation.yield(AnalyzerInput(buffer: input))
        continuation.finish()
        let collected = Task {
            var text = ""
            for try await result in transcriber.results where result.isFinal {
                text += String(result.text.characters)
            }
            return text
        }
        try await analyzer.start(inputSequence: stream)
        try await analyzer.finalizeAndFinishThroughEndOfInput()
        print(try await collected.value)
    }
    static func main() async {
        do { try await recognize() }
        catch { FileHandle.standardError.write(Data("本地中文转写失败 \(error)\n".utf8)); exit(1) }
    }
}
