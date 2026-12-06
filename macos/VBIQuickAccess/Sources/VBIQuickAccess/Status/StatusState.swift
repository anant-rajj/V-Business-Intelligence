import Foundation
import Combine

enum QuickAccessState: Equatable {
    case idle
    case input
    case submitting
    case thinking
    case saving
    case completed
    case error(String)
}

@MainActor
final class QuickAccessStateManager: ObservableObject {
    @Published private(set) var state: QuickAccessState = .idle
    @Published private(set) var lastRequestID: String?
    @Published private(set) var lastPrompt: String?
    @Published private(set) var lastError: String?
    @Published private(set) var lastResponsePreview: String?

    func setState(_ newState: QuickAccessState) {
        state = newState
        if case .error(let message) = newState {
            lastError = message
        }
    }

    func setRequest(_ id: String, prompt: String) {
        lastRequestID = id
        lastPrompt = prompt
    }

    func setRequestID(_ id: String) {
        lastRequestID = id
    }

    func setResponsePreview(_ text: String) {
        lastResponsePreview = String(text.prefix(500))
    }

    func reset() {
        state = .idle
        lastError = nil
    }
}
