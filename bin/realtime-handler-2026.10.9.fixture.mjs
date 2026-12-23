// Excerpts of @openclaw/voice-call 2026.10.9 dist/.setup/realtime-handler-Bk58m6fC.mjs (MIT, OpenClaw contributors),
// kept only so the two changes PROCURATOR makes to it can be tested without the full package. Not loaded at runtime.
// import { REALTIME_VOICE_AGENT_CONSULT_TOOL_NAME, … } (the package's own import line, shortened)
class RealtimeAudioPacer {
	sendMark(name) {
		if (this.closed || !name) return;
		this.queue.push({
			type: "mark",
			name
		});
		this.ensurePump();
	}
	acknowledgeMark(name) {
		if (this.closed || !name) return;
		const boundaryIndex = this.markBoundaries.findIndex((boundary) => boundary.name === name);
		if (boundaryIndex < 0) return;
		const boundary = this.markBoundaries[boundaryIndex];
		this.markBoundaries.splice(0, boundaryIndex + 1);
		if (!boundary) return;
		while (this.playbackSegments.length > 0) {
			const head = this.playbackSegments[0];
			if (!head || head.sentMs < head.totalMs || head.lastSentEndMs === void 0 || head.lastSentEndMs > boundary.sentMs) break;
			this.playbackSegments.shift();
			this.retiredAudioMs += head.sentMs;
			if (head.itemId !== void 0) this.retiredItemOffsets.set(head.itemId, (this.retiredItemOffsets.get(head.itemId) ?? 0) + head.sentMs);
		}
		this.confirmedPlayedMs = Math.max(this.confirmedPlayedMs, Math.min(boundary.sentMs, this.sentAudioMs));
	}
	/** Clear queued audio and notify the provider stream. */
	clearAudio() {
		if (this.closed) return 0;
		const clearedAudioBytes = this.queuedAudioBytes;
		this.resetPlaybackState();
		this.params.send(this.params.serializer.serializeClear());
		return clearedAudioBytes;
	}
	hasPendingAudio() {
		return !this.closed && (this.queuedAudioBytes > 0 || this.timer !== null);
	}
}
function bindTelephony(session, audioPacer, pendingMarkAcks, ws, closeBinding, activity, hostSpeech) {
		const telephonyBinding = {
			bridge: session,
			acknowledgeCarrierMark: (markName) => {
				audioPacer.acknowledgeMark(markName);
				if (!markName) return;
				const acknowledge = pendingMarkAcks.get(markName);
				if (acknowledge) {
					pendingMarkAcks.delete(markName);
					acknowledge();
				}
			},
			close: (cause) => closeBinding(cause),
			endCall: () => {
				closeBinding();
				if (ws.readyState === WebSocket.OPEN) ws.close(1e3, "Call ended");
			},
			noteMediaActivity: () => activity.noteMedia(),
			playVoicemail: (speechInstructions) => hostSpeech.speak(speechInstructions),
			retire: () => {
				closeBinding();
			}
		};
		return telephonyBinding;
}
class RealtimeHandler {
	async executeEndCallTool(params) {
		const binding = this.activeTelephonyBindingsByCallId.get(params.callId);
		if (!binding || binding.bridge !== params.bridge || !this.isActiveBridgeOwner(params.callId, params.bridge)) return;
		let result;
		try {
			result = await this.manager.endCall(params.callId);
		} catch (error) {
			result = {
				success: false,
				error: formatErrorMessage(error)
			};
		}
		if (this.activeTelephonyBindingsByCallId.get(params.callId) !== binding || !this.isActiveBridgeOwner(params.callId, params.bridge)) return;
		if (!result.success) {
			const toolResult = { error: `Could not end the current phone call: ${result.error?.trim() || "the telephony provider returned no reason"}. Tell the caller the call could not be ended and they can hang up or ask you to try again.` };
			await params.bridge.submitToolResult(params.bridgeCallId, toolResult);
			params.harness.emit({
				type: "tool.error",
				turnId: params.turnId,
				callId: params.bridgeCallId,
				payload: {
					name: REALTIME_VOICE_END_CALL_TOOL_NAME,
					result: toolResult
				},
				final: true
			});
			return;
		}
		params.harness.emit({
			type: "tool.result",
			turnId: params.turnId,
			callId: params.bridgeCallId,
			payload: {
				name: REALTIME_VOICE_END_CALL_TOOL_NAME,
				result: { success: true }
			},
			final: true
		});
		binding.endCall();
	}
	async executeToolCall(bridge, callId, bridgeCallId, name, args, turnId, harness, userTranscriptOwner, consultTranscript, delegation) {
		if (name === "openclaw_end_call") {
			await this.executeEndCallTool({
				bridge,
				callId,
				bridgeCallId,
				turnId,
				harness
			});
			return;
		}
		const handler = this.toolHandlers.get(name);
		return handler;
	}
	async admissionExcerpt(callId, callSid, callRecord, ws, preparedCall, emitCallEnd, admissionAbandoned, abandonAdmission) {
		let registration;
		let sessionPolicy;
		try {
			registration = this.resolveCallRegistration(callRecord);
			sessionPolicy = resolveRealtimeVoiceSessionPolicy({
				isAgentProxy: false,
				capabilities: registration.capabilities,
				configuredToolPolicy: this.config.toolPolicy,
				configuredConsultPolicy: this.config.consultPolicy === "always" ? "always" : "auto",
				requireWakeName: void 0,
				configuredWakeNames: void 0,
				cfg: this.coreConfig ?? {},
				agentId: registration.agentId
			});
		} catch (error) {
			console.error(`[voice-call] Failed to resolve realtime call registration callId=${callId} providerCallId=${callSid}: ${formatErrorMessage(error)}`);
			if (!this.activeBridgesByCallId.has(callId)) emitCallEnd("error");
			ws.close(1011, "Check realtime configuration for routed agent");
			return null;
		}
		const { baseFields } = preparedCall;
		let initialGreeting;
		await this.manager.updateCallMetadata(callRecord, (metadata) => {
			if (metadata) {
				initialGreeting = typeof metadata.initialMessage === "string" ? metadata.initialMessage : void 0;
				delete metadata.initialMessage;
			}
			return metadata;
		});
		await this.manager.processEvent({
			id: `realtime-answered-${callSid}`,
			callId,
			type: "call.answered",
			...baseFields
		});
		if (admissionAbandoned()) {
			await abandonAdmission();
			return null;
		}
		if (this.manager.getCallByProviderCallId(callSid) !== callRecord) {
			ws.close(1008, "Call is no longer active");
			return null;
		}
		return { registration, initialGreeting };
	}
}
export { RealtimeCallHandler };
