/* How to do each lift. `at` is the moment of the rep that a step is about, so the 3D figures can hold it. */
export const LESSONS = {
  squat: {
    muscles: "Thighs and hips do most of the work. Your core and the backs of your legs help.",
    ready: ["Feet about as wide as your shoulders, toes turned out a little.", "Bar on your upper back, not on your neck. Hands just outside your shoulders.", "Set the safety bars just below your lowest point. No weight yet? Cross your arms and squat."],
    steps: [{ text: "Breathe in and tighten your stomach.", at: 0 }, { text: "Sit down between your knees. Keep your whole foot on the floor.", at: .5 }, { text: "Go until your hips reach knee height.", at: 1 }, { text: "Push the floor away and breathe out. Hips and chest rise together.", at: .45 }],
    stop: "Sharp pain in the knee or back means stop. Stretching and burning in the muscle is normal.",
  },
  press: {
    muscles: "Shoulders do most of the work. The backs of your arms and your core help.",
    ready: ["Feet as wide as your hips. Squeeze your glutes.", "Hold the bar or dumbbells at your shoulders, elbows slightly in front.", "Start light. This is the weakest of the three lifts for most people."],
    steps: [{ text: "Breathe in and pull your ribs down.", at: 0 }, { text: "Press straight up, close to your face. Breathe out.", at: .5 }, { text: "Finish with your arms straight, over the middle of your feet.", at: 1 }, { text: "Lower it slowly to your shoulders.", at: .35 }],
    stop: "If you have to lean back to finish, the weight is too heavy. Stop if your shoulder pinches.",
  },
  bench: {
    muscles: "Your chest does most of the work. The backs of your arms and the fronts of your shoulders help.",
    ready: ["Eyes under the bar, both feet flat on the floor.", "Squeeze your shoulder blades together, and keep them there.", "Never bench alone without safety bars or a spotter. Leave the bar clips off if you have neither."],
    steps: [{ text: "Straight arms, bar over your shoulders. Breathe in.", at: 0 }, { text: "Lower it slowly, elbows at about 45 degrees from your body.", at: .55 }, { text: "Touch your chest lightly. Don't bounce.", at: 1 }, { text: "Push up and breathe out until your arms are straight.", at: .4 }],
    stop: "Rack it while you still have a rep left. Stop if your shoulder hurts.",
  },
  curl: {
    muscles: "The fronts of your upper arms do the work. Your forearms help.",
    ready: ["Stand tall, feet as wide as your hips.", "Hold a bar or dumbbells with your palms facing forward, arms hanging straight.", "With alternating dumbbells, the coach counts one arm. Type the weight of both dumbbells together."],
    steps: [{ text: "Breathe in. Elbows by your ribs.", at: 0 }, { text: "Curl up and breathe out. Only your forearms move.", at: .5 }, { text: "Bring your hands close to your shoulders and squeeze.", at: 1 }, { text: "Lower slowly until your arms are straight.", at: .35 }],
    stop: "If you have to swing to get it up, the weight is too heavy. Stop if your elbow or wrist hurts.",
  },
};
