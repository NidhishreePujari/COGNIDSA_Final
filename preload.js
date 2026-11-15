/**
 * CogniDSA Electron Preload Script.
 * 
 * Exposes a safe window.cogniDSA IPC bridge to the renderer process
 * with contextIsolation enabled and nodeIntegration disabled.
 */

const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('cogniDSA', {
  runSession: (learnerId, concept, problem) => {
    return ipcRenderer.invoke('run-session', { learnerId, concept, problem });
  },
  getLearners: () => {
    return ipcRenderer.invoke('get-learners');
  },
  createLearner: (learnerId) => {
    return ipcRenderer.invoke('create-learner', { learnerId });
  },
  getLearnerConcepts: (learnerId) => {
    return ipcRenderer.invoke('get-learner-concepts', { learnerId });
  },
  logChatEvidence: (payload) => {
    return ipcRenderer.invoke('log-chat-evidence', payload);
  },
  logHesitationEvidence: (payload) => {
    return ipcRenderer.invoke('log-hesitation-evidence', payload);
  },
  askTutor: (payload) => {
    return ipcRenderer.invoke('ask-tutor', payload);
  },
  startTestSession: (learnerId, concept, problem) => {
    return ipcRenderer.invoke('start-test', { learnerId, concept, problem });
  },
  evaluateTestSubmission: (payload) => {
    return ipcRenderer.invoke('evaluate-test', payload);
  },
  generateQuiz: (payload) => {
    return ipcRenderer.invoke('generate-quiz', payload);
  },
  submitQuiz: (payload) => {
    return ipcRenderer.invoke('submit-quiz', payload);
  },
  getQuizState: (learnerId, concept, suiteId) => {
    return ipcRenderer.invoke('quiz-state', { learnerId, concept, suiteId });
  }
});
