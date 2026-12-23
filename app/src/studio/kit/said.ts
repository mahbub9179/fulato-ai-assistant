/** Words the tools look for: emoji that fit a word, words that make people stay, small words that say nothing, and words to bleep. */
const E = (s: string) => s.trim().split('\n').flatMap((l) => { const [e, w] = l.trim().split(' ', 2), rest = l.trim().slice(e.length + 1); return w ? rest.split(',').map((x) => [x.trim(), e] as [string, string]) : [] })
export const EMOJI = new Map<string, string>(E(`
🔥 fire,hot,amazing,awesome,trending,viral,আগুন,ভাইরাল,दमदार
💰 money,cash,rich,income,profit,salary,taka,dollar,dollars,টাকা,আয়,লাভ,पैसा
📈 grow,growth,increase,success,sales,বৃদ্ধি,সফল,सफलता
📉 loss,drop,decrease,fall,ক্ষতি
❤️ love,heart,ভালোবাসা,হৃদয়,प्यार
😂 funny,laugh,joke,lol,হাসি,মজা
😱 shocking,shocked,scary,unbelievable,ভয়,অবাক
🤔 think,why,question,wonder,ভাবুন,কেন,প্রশ্ন
💡 idea,tip,trick,learn,secret,আইডিয়া,টিপস,কৌশল,শিখুন
⚠️ warning,danger,careful,mistake,mistakes,সাবধান,ভুল,বিপদ
✅ yes,done,correct,right,easy,ঠিক,সহজ
❌ no,never,wrong,stop,না,কখনো
⏰ time,minute,minutes,hour,hours,today,deadline,সময়,মিনিট,ঘণ্টা,আজ
🚀 start,launch,fast,speed,boost,শুরু,দ্রুত
🎯 goal,target,focus,লক্ষ্য
🏆 win,winner,best,champion,জয়,সেরা
💪 strong,power,work,gym,workout,শক্তি,কাজ
🎉 party,celebrate,birthday,congratulations,উৎসব,জন্মদিন,অভিনন্দন
📱 phone,mobile,app,ফোন,মোবাইল,অ্যাপ
💻 computer,laptop,code,software,website,কম্পিউটার,ল্যাপটপ
🎥 video,camera,film,movie,ভিডিও,ক্যামেরা
🎵 music,song,sing,গান
🍕 pizza
🍔 burger,food,eat,খাবার,খাওয়া
☕ coffee,tea,চা,কফি
🏠 home,house,বাড়ি,ঘর
🚗 car,drive,গাড়ি
✈️ travel,flight,trip,fly,ভ্রমণ
🌍 world,earth,country,পৃথিবী,দেশ
🌙 night,sleep,রাত,ঘুম
☀️ sun,morning,summer,সকাল
🌧️ rain,বৃষ্টি
📚 book,books,study,read,school,বই,পড়া,স্কুল
✍️ write,script,লেখা
🧠 brain,smart,mind,mindset,মস্তিষ্ক
👀 look,watch,see,দেখুন,দেখো
👇 below,comment,link,নিচে,কমেন্ট
👉 follow,subscribe,click,ফলো,সাবস্ক্রাইব
🎁 free,gift,bonus,ফ্রি,উপহার
🛒 buy,shop,shopping,order,কিনুন,অর্ডার
👨‍👩‍👧 family,পরিবার
👶 baby,kid,kids,child,children,শিশু,বাচ্চা
🐶 dog,কুকুর
🐱 cat,বিড়াল
⚽ football,soccer,ফুটবল
🏏 cricket,ক্রিকেট
🤝 deal,together,partner,friends,friend,বন্ধু,একসাথে
😢 sad,cry,কষ্ট,কান্না
😡 angry,hate,রাগ
🙏 thanks,thank,please,pray,ধন্যবাদ
💯 hundred,perfect,percent,১০০,নিখুঁত
🔒 security,safe,password,lock,private,নিরাপদ,পাসওয়ার্ড
🤖 ai,robot,রোবট
`))
export const HOOKS = new Set('why how what secret secrets never always mistake mistakes nobody everyone truth stop imagine surprising actually crazy worst best biggest first free money story changed change learned proven simple warning hack trick finally believe wrong কেন কিভাবে কীভাবে রহস্য কখনো ভুল সেরা সবচেয়ে সত্যি অবাক প্রথম টাকা গল্প সহজ শিখুন জানেন क्यों कैसे राज गलती सबसे'.split(' '))
export const SMALL = new Set("the a an and or but if then so of to in on at by for with from as is are was were be been being am do does did have has had will would can could should may might must this that these those it its he she they we you i me my your our their his her them us not no yes very just really also there here when where who which what why how all any some more most much many than too up down out over about into going get got go gets like know think want say said one two let lets thing things because before after again now still even ever only own same other such way well okay ok right আমি আমরা তুমি তোমরা আপনি আপনার আমার আমাদের তার তাদের এই এটা সেই ও এবং কিন্তু যে যদি তাহলে হয় হবে হয়ে হচ্ছে ছিল আছে নেই না করে করা করতে করছি থেকে জন্য সাথে মধ্যে একটা একটি কি কী কেন তো আর খুব অনেক সব".split(' '))
/** Words that are bleeped when the user has not made a list. It is only shown with its middle letters covered. */
export const RUDE = 'fuck, fucking, fucked, fucker, motherfucker, shit, shitty, bullshit, bitch, bitches, asshole, bastard, dick, pussy, cunt, slut, whore, damn'
export const veil = (s: string) => (s.length < 3 ? s : s[0] + '*'.repeat(Math.max(1, s.length - 2)) + s[s.length - 1])
export const split = (s: string) => s.split(/[,\n;]+/).map((x) => x.trim().toLowerCase().normalize('NFC')).filter(Boolean)
