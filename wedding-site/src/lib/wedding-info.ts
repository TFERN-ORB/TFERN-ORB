// Fixed facts about the wedding weekend. Deadlines live in the database
// (src/lib/settings.ts) since Day 1's is still open and Day 2's tentative
// deadline may need adjusting; everything else here is static copy.

export const WEDDING = {
  coupleNames: "Tom & Rachel",
  day1: {
    label: "Day 1",
    date: "Friday 1 October 2027",
    venue: "Hazel Gap Barn",
  },
  day2: {
    label: "Day 2",
    date: "Saturday 2 October 2027",
    venue: "3 Trent Lane, Weston-on-Trent",
    timeDisplay: "2pm (to be confirmed)",
    timeTbcNote:
      "Time to be confirmed — we'll update this page and email you once it's locked in.",
  },
  accommodation: {
    house: {
      title: "The house",
      body: "We've secured a five-bedroom house nearby for two nights, for those who'd like to stay close by across the whole weekend.",
    },
    hotel: {
      title: "Wedding night hotel recommendation",
      name: "Browns of Holbeck, Welbeck Estate",
      body: "If you'd rather stay somewhere on the wedding night itself, this is our recommendation nearby.",
    },
  },
  day2TentativeCopy:
    "Not sure yet? Let us know by 1st April 2027 and we'll keep a place for you.",
} as const;
