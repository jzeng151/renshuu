export const questions = [
  {
    pattern: '〜たら',
    context: 'A parcel is on its way. Ask your housemate to let you know once it arrives.',
    sentence: '荷物が＿＿、連絡してね。',
    translation: 'Let me know when the parcel arrives.',
    choices: [
      { text: '届くと', why: 'This sets up an automatic result. Your housemate still has to act on your request.' },
      { text: '届いたら', correct: true, why: 'The request takes effect once it arrives. The arrival comes first, then the message.' },
      { text: '届くなら', why: 'This takes the expected delivery as a premise for advice, rather than saying when to act.' },
    ],
  },
  {
    pattern: '〜ば',
    context: 'A classmate asks what they need to enter the library. A student ID alone is enough.',
    sentence: '学生証さえ＿＿、図書館に入れます。',
    translation: 'As long as you have a student ID, you can enter the library.',
    choices: [
      { text: 'なければ', why: 'This makes not having an ID the condition for entry.' },
      { text: 'あっても', why: '“Even if you have one” sets up a surprise, such as being turned away despite having ID.' },
      { text: 'あれば', correct: true, why: 'The condition is simply having the card. That alone is enough for entry, so you don’t need another form of ID.' },
    ],
  },
  {
    pattern: '〜と',
    context: 'Explain what a ticket machine does every time someone presses this button.',
    sentence: 'このボタンを＿＿、切符が出ます。',
    translation: 'When you press this button, a ticket comes out.',
    choices: [
      { text: '押すと', correct: true, why: 'The ticket is an automatic result of pressing the button. Nobody is being asked to do anything.' },
      { text: '押すなら', why: '“If you’re going to press it” takes someone’s plan as the starting point for advice.' },
      { text: '押さないと', why: 'This says a ticket comes out if you don’t press the button.' },
    ],
  },
  {
    pattern: '〜なら',
    context: 'Your friend just mentioned a hike tomorrow. Suggest something they should do tonight.',
    sentence: '「明日、山に登るよ」「＿＿、今夜のうちに地図を準備してね」',
    translation: '“I’m climbing a mountain tomorrow.” “In that case, get a map ready tonight.”',
    choices: [
      { text: '登ったら', why: 'This would make the climb come first. Tonight is still before the climb.' },
      { text: '登るなら', correct: true, why: 'You’re responding to a plan. The advice can apply before the climb even starts.' },
      { text: '登ると', why: 'Preparing a map is a request, not something that automatically happens when you climb.' },
    ],
  },
  {
    pattern: '〜ことにする',
    context: 'After weighing up your options, tell a friend what you decided for yourself.',
    sentence: '今年は一人で旅行する＿＿。',
    translation: 'I decided to travel alone this year.',
    choices: [
      { text: 'ことになった', why: 'This reports how the arrangements turned out, without saying you made the choice.' },
      { text: 'つもりだった', why: 'This looks back at an earlier intention, which may have changed.' },
      { text: 'ことにした', correct: true, why: 'The past form reports your own decision. It’s more than an intention, even if the trip is still ahead.' },
    ],
  },
  {
    pattern: '〜ようにする',
    context: 'Tell a coworker about a reading habit you make a conscious effort to keep up.',
    sentence: '毎晩、寝る前に少し本を読む＿＿。',
    translation: 'I make a point of reading a little before bed every night.',
    choices: [
      { text: 'ようにしています', correct: true, why: 'The ongoing form highlights the effort you keep making, not just a decision you made once.' },
      { text: 'ようになりました', why: 'This reports a change in your routine: you’ve started reading. It doesn’t emphasize trying to keep it up.' },
      { text: 'ことにしました', why: 'This reports the decision to read, not what you regularly do to follow through.' },
    ],
  },
  {
    pattern: '〜うちに',
    context: 'It’s hot out. Encourage your friend to eat their ice cream before it melts.',
    sentence: 'アイスが溶けない＿＿、食べてね。',
    translation: 'Eat your ice cream before it melts.',
    choices: [
      { text: 'ので', why: 'This gives a reason: “because it won’t melt.” That removes the urgency.' },
      { text: 'うちに', correct: true, why: 'The negative verb describes the window while the ice cream hasn’t melted yet. Eat it before that changes.' },
      { text: 'のに', why: '“Even though it won’t melt” introduces a contrast instead of a time limit.' },
    ],
  },
  {
    pattern: '〜ばかり',
    context: 'You moved two weeks ago and still feel new here. Explain why you don’t know the area.',
    sentence: 'この町に引っ越してきた＿＿。',
    translation: 'I only just moved to this town.',
    choices: [
      { text: 'ところです', why: 'This puts you right at the end of the move, as if you’ve just finished moving in.' },
      { text: 'そうです', why: 'This sounds like you heard about someone’s move from another person.' },
      { text: 'ばかりです', correct: true, why: 'The move still feels recent to you. It needn’t have happened a moment ago.' },
    ],
  },
  {
    pattern: '〜ということです',
    context: 'Pass on the museum receptionist’s announcement to your group, without adding your opinion.',
    sentence: '受付の人によると、明日は休館だ＿＿。',
    translation: 'According to the receptionist, the museum will be closed tomorrow.',
    choices: [
      { text: 'ということです', correct: true, why: 'The opening names your source. This ending relays their message rather than presenting a guess.' },
      { text: 'と思います', why: '“I think” makes this your own judgment rather than a report of what you heard.' },
      { text: 'といいですね', why: 'This expresses a hope that the museum will be closed.' },
    ],
  },
  {
    pattern: '〜ていただけませんか',
    context: 'Politely ask a supplier to email you a price quote.',
    sentence: '見積書をメールで＿＿。',
    translation: 'Could you please send me the quote by email?',
    choices: [
      { text: '送ってもいいですか', why: 'This asks whether you may send the quote yourself.' },
      { text: '送っていただけませんか', correct: true, why: 'You’re asking the supplier to do you a favor, not asking permission to send something yourself.' },
      { text: 'お送りしましょうか', why: 'This is a polite offer to do the sending yourself. The supplier should be the sender.' },
    ],
  },
]
