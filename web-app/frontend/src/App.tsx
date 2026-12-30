import React, {
  useState,
  useMemo,
  useRef,
  useEffect,
  useCallback,
} from "react";
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  Bell,
  Calendar,
  Check,
  CheckCircle2,
  Clock,
  Edit3,
  ExternalLink,
  HeartPulse,
  Home,
  Info,
  Loader2,
  MapPin,
  Menu,
  MessageSquare,
  Mic,
  Phone,
  PhoneCall,
  Plus,
  RefreshCw,
  Search,
  Send,
  ShieldAlert,
  Stethoscope,
  Trash2,
  User,
  X,
} from "lucide-react";
import type { SelfCareGuidance } from "./api/client";
import {
  BackendProvider,
  FilterOptionsResponse,
  SimulatedAppointmentRequest,
  SimulatedSlot,
  TriageAnswer,
  TriageTurnResponse,
  cancelSessionAppointmentRequest,
  ensurePatientSession,
  fetchAppointmentRequestDetail,
  fetchFilterOptions,
  fetchProviderDetail,
  fetchProviderSimulatedSlots,
  fetchSessionAppointmentRequests,
  searchProviders,
  requestTriageTurn,
  submitSimulatedAppointmentRequest,
} from "./api/client";

const APP_BRAND = {
  nameFr: "SehaOrientation",
  nameAr: "صحة توجيه",
};

type LangCode = "ar" | "dz" | "fr";

const QUICK_EXAMPLES: Record<LangCode, string[]> = {
  ar: [
    "حمى خفيفة والتهاب الحلق",
    "صداع مستمر منذ أيام",
    "ألم في الصدر وضيق التنفس",
  ],
  dz: [
    "عندي السخانة وقجرمي يوجعني",
    "راسي يوجعني بزاف هاذ الأيام",
    "عندي وجع في صدري وضيقة نفس",
  ],
  fr: [
    "Légère fièvre et mal de gorge",
    "Maux de tête persistants depuis quelques jours",
    "Douleur à la poitrine et essoufflement",
  ],
};

function detectLanguageFromText(
  text: string,
  fallbackLang: LangCode = "ar",
): LangCode {
  const clean = (text || "").trim();
  if (!clean) return fallbackLang;

  const hasArabicScript = /[\u0600-\u06FF]/.test(clean);
  if (hasArabicScript) {
    const darijaKeywords = [
      "راني",
      "عندي",
      "وجعني",
      "يوجعني",
      "بزاف",
      "شوية",
      "والو",
      "لاباس",
      "واش",
      "كيفاش",
      "دروك",
      "بارح",
      "البارح",
      "سخانة",
      "قرجومة",
      "سطرة",
      "فاشل",
      "مبوشي",
      "ماشي",
      "برك",
    ];
    const isDarija = darijaKeywords.some((kw) => clean.includes(kw));
    return isDarija ? "dz" : "ar";
  }

  return "fr";
}

const TRANSLATIONS: Record<LangCode, any> = {
  ar: {
    dir: "rtl",
    langName: "العربية",
    nav: {
      home: "الرئيسية",
      chat: "المحادثة",
      result: "نتيجة التوجيه",
      providers: "البحث عن طبيب",
      reminders: "طلباتي وتذكيراتي",
    },
    home: {
      greetingAr: "مرحباً! كيف يمكنني مساعدتك اليوم؟",
      greetingFr: "Bonjour ! Comment puis-je vous aider aujourd'hui ?",
      instruction:
        "صف الأعراض التي تشعر بها بكلماتك الخاصة، بالعربية أو بالفرنسية أو بالدارجة الجزائرية.",
      initialSymptomsNotice:
        "ملاحظة: استخراج الأعراض من النص غير متاح بعد؛ تبدأ الأسئلة دون استخدام الوصف المكتوب.",
      placeholder: "اكتب هنا ما تشعر به... (مثال: أشعر بحمى خفيفة أو صداع)",
      sendBtn: "إرسال",
      micTooltip: "الإدخال الصوتي (قريباً - قيد التطوير)",
      micNotice: "ميزة التعرف الصوتي ستكون متاحة قريباً. يمكنك الكتابة الآن.",
      quickExamplesTitle: "أمثلة سريعة",
    },
    chat: {
      title: "مساعد التوجيه الصحي الأولي",
      subtitle: "أجب عن الأسئلة التالية لنتمكن من توجيهك بشكل مناسب",
      progress: "السؤال {current}",
      restart: "محادثة جديدة",
      answers: { yes: "نعم", no: "لا" },
      serviceError: "تعذر بدء التقييم الآن. يرجى المحاولة لاحقاً.",
      needsReview: "لا يمكن تحديد التوجيه بأمان من الإجابات الحالية.",
      micNotice: "الإدخال الصوتي قيد التطوير (عنصر واجهة تجريبي).",
      quickExamplesTitle: "أمثلة سريعة",
      viewOrientationBtn: "عرض نتيجة التوجيه",
      followUps: {
        q1: "فهمت ذلك. منذ متى بدأت هذه الأعراض، وهل تزداد حدتها مع الوقت؟",
        q2: "شكراً لتوضيحك. هل لديك أمراض مزمنة أو أعراض أخرى مصاحبة مثل الدوار أو صعوبة التنفس؟",
        done: "شكراً لك على إجاباتك. اكتمل التقييم الأولي، يمكنك الآن الاطلاع على نتيجة التوجيه.",
      },
    },
    result: {
      title: "نتيجة التوجيه الأولي",
      disclaimer:
        "تنبيه: هذه النتيجة تمثل توجيهاً أولياً لأغراض الفرز الصحي فقط ولا تُعد تشخيصاً طبياً.",
      summaryTitle: "ملخص الأعراض المذكورة",
      needsReview: {
        heading: "تعذر الوصول إلى توجيه موثوق",
        description:
          "لم يتمكن التقييم من تحديد توجيه موثوق. تواصل مع مختص صحي إذا كنت قلقاً بشأن الأعراض.",
        continueAssessment: "العودة إلى المحادثة",
        findProvider: "البحث عن مختص صحي",
      },
      orientations: {
        emergency: {
          badge: "حالة استعجالية",
          heading: "يرجى التوجه فوراً إلى مصلحة الاستعجالات الطبية",
          description:
            "الأعراض التي وصفتها تستدعي تقييماً طبياً عاجلاً. لا تنتظر حجز موعد عادي.",
          stepsTitle: "إرشادات فورية",
          steps: [
            "توجه مباشرة إلى أقرب مصلحة استعجالات طبية.",
            "لا تقُد السيارة بنفسك؛ اطلب المساعدة من أحد أفراد العائلة أو اتصل بالإسعاف.",
            "ابقَ في وضعية مريحة وتجنب أي مجهود بدني.",
          ],
          emergencyNumbersTitle: "أرقام الطوارئ في الجزائر",
          contacts: [
            { label: "الحماية المدنية", number: "14" },
            { label: "الإسعاف الطبي الاستعجالي (SAMU)", number: "1021" },
          ],
          noBookingNote:
            "تم إخفاء خيار البحث عن مواعيد عادية لأن حالتك تتطلب رعاية استعجالية فورية.",
        },
        consultation: {
          badge: "يُنصح باستشارة طبية",
          heading: "يُوصى باستشارة طبيب مختص أو طبيب عام",
          description:
            "بناءً على إجاباتك، لا تظهر علامات خطر استعجالي فوري، ولكن يُنصح بفحص طبي لتقييم حالتك بدقة.",
          suggestedTypeLabel: "نوع الرعاية المقترحة",
          suggestedTypeValue: "استشارة في الطب العام أو التخصص المناسب",
          ctaProviders: "البحث عن طبيب أو مؤسسة صحية",
        },
        non_urgent: {
          badge: "توجيه غير استعجالي",
          heading: "معلومات عامة للعناية الذاتية",
          description:
            "هذه معلومات عامة وليست تشخيصاً ولا تغني عن المشورة الطبية. إذا ساءت الأعراض أو كنت قلقاً، تواصل مع مختص صحي.",
          tipsTitle: "إرشادات مرتبطة بالأعراض المذكورة",
          seekHelpTitle: "متى تطلب المساعدة الطبية",
          sourcesTitle: "المصادر",
          noSpecificGuidance:
            "لا تتوفر إرشادات موثقة خاصة بالأعراض المذكورة. إذا استمرت الأعراض أو ساءت أو كنت قلقاً، تواصل مع مختص صحي.",
          ctaOptionalProviders: "تصفح الأطباء المتاحين (اختياري)",
        },
      },
      newAssessment: "إجراء تقييم جديد",
    },
    providers: {
      title: "دليل الأطباء والمؤسسات الصحية",
      subtitle:
        "ابحث حسب الاسم أو الولاية أو البلدية أو التخصص. يتم عرض البيانات المتوفرة فقط دون أي افتراضات.",
      workflowBanner:
        'تنبيه هام: لا يوجد ربط مباشر مع العيادات حالياً. إرسال طلب موعد يُنشئ "طلباً تجريبياً قيد الانتظار" فقط ولا يُعد تأكيداً حقيقياً للموعد.',
      filters: {
        search: "بحث بالاسم أو العنوان",
        searchPlaceholder: "اسم الطبيب، العيادة، أو المنطقة...",
        wilaya: "الولاية",
        allWilayas: "كل الولايات",
        commune: "البلدية",
        allCommunes: "كل البلديات",
        specialty: "التخصص",
        allSpecialties: "كل التخصصات",
        type: "نوع المؤسسة",
        allTypes: "كل الأنواع",
        hasPhoneOnly: "التي تتوفر على رقم هاتف فقط",
      },
      resultsCount: "عدد النتائج المطابقة: {count}",
      card: {
        unnamed: "اسم المؤسسة غير متوفر في المصدر",
        specialtyMissing: "التخصص غير محدد",
        addressMissing: "العنوان غير متوفر",
        phoneMissing: "رقم الهاتف غير متوفر",
        hoursLabel: "ساعات العمل",
        hoursMissing: "غير متوفرة في البيانات",
        verificationLabel: "حالة التحقق",
        detailsAndSlotsBtn: "التفاصيل وطلب موعد تجريبي",
        callBtn: "اتصال",
        saveReminderBtn: "تذكير شخصي",
      },
      modal: {
        title: "تفاصيل المؤسسة وطلب موعد تجريبي (محاكاة)",
        simulationWarning:
          "تنبيه: هذا النظام تجريبي (Simulation) وغير متصل بنظام العيادة. إرسال الطلب يسجل طلباً قيد الانتظار في جلستك فقط ولا يؤكد موعداً فعلياً.",
        selectDate: "اختر التاريخ المطلوب",
        selectSlot: "اختر توقيتاً تجريبياً متاحاً",
        slotBooked: "محجوز تجريبياً",
        patientName: "الاسم الكامل للمريض",
        patientPhone: "رقم هاتف المريض",
        notes: "ملاحظات إضافية (اختياري)",
        submitRequest: "إرسال طلب موعد تجريبي (غير مؤكد)",
        submitting: "جاري الإرسال...",
        successBanner:
          "تم تسجيل طلب الموعد التجريبي بنجاح (الحالة: تجريبي / قيد الانتظار — غير مؤكد من العيادة).",
      },
      empty: "لا توجد نتائج مطابقة لمعايير البحث الحالية.",
    },
    reminders: {
      title: "طلبات المواعيد التجريبية وتذكيراتي",
      subtitle:
        "سجل طلبات المواعيد التجريبية المرتبطة بجلستك الحالية، بالإضافة إلى تذكيراتك الشخصية.",
      simulatedSectionTitle: "طلبات المواعيد التجريبية (مرتبطة بجلستك)",
      simulatedEmpty: "لم تقم بإرسال أي طلب موعد تجريبي في هذه الجلسة بعد.",
      simulatedBadge: "طلب تجريبي قيد الانتظار (غير مؤكد من العيادة)",
      cancelledBadge: "طلب ملغى",
      cancelRequestBtn: "إلغاء الطلب",
      viewDetailsBtn: "التفاصيل",
      personalSectionTitle: "تذكيراتي الشخصية اليدوية",
      addBtn: "إضافة تذكير شخصي",
      formTitle: "تسجيل تذكير موعد شخصي",
      editTitle: "تعديل التذكير",
      fields: {
        provider: "اسم الطبيب أو المؤسسة الصحية",
        date: "التاريخ",
        time: "الوقت",
        address: "العنوان",
        notes: "ملاحظات شخصية",
        status: "الحالة",
      },
      statuses: {
        planned: "مخطط له",
        attended: "تم الحضور",
        cancelled: "ملغى",
      },
      saveBtn: "حفظ التذكير",
      cancelBtn: "إلغاء",
      empty: "لا توجد تذكيرات شخصية مسجلة حالياً.",
      personalBadge: "تذكير شخصي",
    },
  },

  dz: {
    dir: "rtl",
    langName: "الدارجة الجزائرية",
    nav: {
      home: "الرئيسية",
      chat: "المحادثة",
      result: "نتيجة التوجيه",
      providers: "حوس على طبيب",
      reminders: "طلباتي وتذكيراتي",
    },
    home: {
      greetingAr: "مرحباً! كيف يمكنني مساعدتك اليوم؟",
      greetingFr: "Bonjour ! Comment puis-je vous aider aujourd'hui ?",
      instruction: "احكيلنا واش راك تحس بالدارجة، العربية ولا الفرنسية.",
      initialSymptomsNotice:
        "ملاحظة: استخراج الأعراض من النص مازال ما تفعّلش؛ الأسئلة تبدأ بلا ما تستعمل الوصف المكتوب.",
      placeholder:
        "اكتب واش يوجعك هنا... (مثال: عندي سخانة خفيفة ولا راسي يسطر)",
      sendBtn: "ابعث",
      micTooltip: "التسجيل الصوتي (قريباً)",
      micNotice: "خاصية الصوت راح تتفعل قريباً. تقدر تكتب دروك.",
      quickExamplesTitle: "أمثلة سريعة",
    },
    chat: {
      title: "مساعد التوجيه الصحي الأولي",
      subtitle: "جاوب على هاد الأسئلة باش نعاونوك تتوجه مليح",
      progress: "السؤال {current}",
      restart: "ابدأ من جديد",
      answers: { yes: "إيه", no: "لا" },
      serviceError: "ما قدرناش نبدأو التقييم دروك. عاود حاول من بعد.",
      needsReview: "ما قدرناش نحددو التوجيه بأمان بالإجابات الحالية.",
      micNotice: "الميكروفون تجريبي حالياً.",
      quickExamplesTitle: "أمثلة سريعة",
      viewOrientationBtn: "شوف نتيجة التوجيه",
      followUps: {
        q1: "فهمتك. عندها شحال ملي بداتك هاد الأعراض، وراها تزيد ولا راهي مستقرة؟",
        q2: "يعطيك الصحة. ياك ما عندكش أمراض مزمنة ولا أعراض وحدوخرين كيما الدوخة ولا ضيق النفس؟",
        done: "بارك الله فيك على إجاباتك. كملنا التقييم الأولي، تقدر دروك تشوف التوجيه المناسب ليك.",
      },
    },
    result: {
      title: "نتيجة التوجيه الأولي",
      disclaimer:
        "تنبيه: هاد النتيجة هي توجيه أولي برك وما تعوضش تشخيص الطبيب.",
      summaryTitle: "ملخص الأعراض اللي ذكرتها",
      needsReview: {
        heading: "ما قدرناش نحددو توجيه موثوق",
        description:
          "ما قدرش التقييم يحدد توجيه موثوق. سقسي مختص صحي إذا كنت قلقان على الأعراض.",
        continueAssessment: "ارجع للمحادثة",
        findProvider: "حوس على مختص صحي",
      },
      orientations: {
        emergency: {
          badge: "حالة استعجالية",
          heading: "لازم تروح في الحين لمصلحة الاستعجالات",
          description:
            "الأعراض اللي حكيتهم يستحقو فحص طبي عاجل دروك. ما تستناش رونديفو عادي.",
          stepsTitle: "واش لازم دير دروك",
          steps: [
            "روح مباشرة لأقرب مصلحة استعجالات طبية.",
            "ما تسوقش وحدك؛ خلي واحد من الدار يديك ولا عيط للإسعاف.",
            "ريح روحك وما دير حتى مجهود.",
          ],
          emergencyNumbersTitle: "أرقام الطوارئ في الجزائر",
          contacts: [
            { label: "الحماية المدنية", number: "14" },
            { label: "الإسعاف الطبي (SAMU)", number: "1021" },
          ],
          noBookingNote:
            "حبسنا البحث على المواعيد العادية على خاطر الحالة تستحق استعجالات فورية.",
        },
        consultation: {
          badge: "ننصحوك باستشارة طبية",
          heading: "من الأفضل يشوفك طبيب عام أو مختص",
          description:
            "على حساب إجاباتك، ما كاينش خطر استعجالي فوري، بصح لازم تفوت عند طبيب باش يفحصك مليح.",
          suggestedTypeLabel: "نوع الفحص المقترح",
          suggestedTypeValue: "استشارة في الطب العام أو التخصص المناسب",
          ctaProviders: "حوس على طبيب ولا عيادة قريبة",
        },
        non_urgent: {
          badge: "حالة غير استعجالية",
          heading: "معلومات عامة للعناية الذاتية",
          description:
            "هاذي معلومات عامة وماشي تشخيص وما تعوضش نصيحة الطبيب. إذا زادت الأعراض ولا كنت قلقان، سقسي مختص صحي.",
          tipsTitle: "إرشادات على حساب الأعراض المذكورة",
          seekHelpTitle: "وقتاش تطلب المساعدة الطبية",
          sourcesTitle: "المصادر",
          noSpecificGuidance:
            "ما كايناش إرشادات موثقة خاصة بالأعراض المذكورة. إذا بقات الأعراض ولا زادت ولا كنت قلقان، سقسي مختص صحي.",
          ctaOptionalProviders: "شوف الأطباء المتاحين (اختياري)",
        },
      },
      newAssessment: "عاود تقييم جديد",
    },
    providers: {
      title: "دليل الأطباء والعيادات",
      subtitle:
        "حوس بالاسم، الولاية، البلدية ولا التخصص. نعرضو غير المعلومات المتوفرة بلا ما نزيدو حتى معلومة.",
      workflowBanner:
        'تنبيه مهم: ما كاينش ربط مباشر مع العيادات دروك. كي تبعث طلب موعد يتسجل كـ "طلب تجريبي قيد الانتظار" برك وماشي تأكيد رسمي للموعد.',
      filters: {
        search: "بحث بالاسم ولا العنوان",
        searchPlaceholder: "اسم الطبيب، العيادة...",
        wilaya: "الولاية",
        allWilayas: "كامل الولايات",
        commune: "البلدية",
        allCommunes: "كامل البلديات",
        specialty: "التخصص",
        allSpecialties: "كامل التخصصات",
        type: "نوع المؤسسة",
        allTypes: "كامل الأنواع",
        hasPhoneOnly: "غير اللي عندهم رقم تيليفون",
      },
      resultsCount: "النتائج اللي لقيناهم: {count}",
      card: {
        unnamed: "اسم المؤسسة غير متوفر في المصدر",
        specialtyMissing: "التخصص غير محدد",
        addressMissing: "العنوان غير متوفر",
        phoneMissing: "رقم الهاتف غير متوفر",
        hoursLabel: "أوقات العمل",
        hoursMissing: "غير متوفرة في البيانات",
        verificationLabel: "حالة التحقق",
        detailsAndSlotsBtn: "التفاصيل وطلب موعد تجريبي",
        callBtn: "اتصل",
        saveReminderBtn: "تذكير شخصي",
      },
      modal: {
        title: "تفاصيل العيادة وطلب موعد تجريبي (محاكاة)",
        simulationWarning:
          "تنبيه: هاد النظام تجريبي وماشي مربوط مع العيادة. كي تبعث الطلب يتسجل كطلب قيد الانتظار في الجلسة تاعك برك وماشي موعد مؤكد.",
        selectDate: "خيّر التاريخ",
        selectSlot: "خيّر الوقت التجريبي المتاح",
        slotBooked: "محجوز تجريبياً",
        patientName: "اسم المريض الكامل",
        patientPhone: "رقم تيليفون المريض",
        notes: "ملاحظات (اختياري)",
        submitRequest: "ابعث طلب موعد تجريبي (غير مؤكد)",
        submitting: "راهو يتبعث...",
        successBanner:
          "تسجل طلب الموعد التجريبي بنجاح (الحالة: تجريبي قيد الانتظار — غير مؤكد من العيادة).",
      },
      empty: "ما لقيناش نتائج تطابق البحث تاعك.",
    },
    reminders: {
      title: "طلبات المواعيد التجريبية وتذكيراتي",
      subtitle:
        "سجل طلبات المواعيد التجريبية تاع الجلسة تاعك، وزيد معاهم تذكيراتك الشخصية.",
      simulatedSectionTitle: "طلبات المواعيد التجريبية (الخاصة بجلستك)",
      simulatedEmpty: "ما بعثت حتى طلب موعد تجريبي في هاد الجلسة.",
      simulatedBadge: "طلب تجريبي قيد الانتظار (غير مؤكد من العيادة)",
      cancelledBadge: "طلب ملغى",
      cancelRequestBtn: "إلغاء الطلب",
      viewDetailsBtn: "التفاصيل",
      personalSectionTitle: "تذكيراتي الشخصية اليدوية",
      addBtn: "زيد تذكير شخصي",
      formTitle: "تسجيل تذكير موعد شخصي",
      editTitle: "تعديل التذكير",
      fields: {
        provider: "اسم الطبيب ولا العيادة",
        date: "التاريخ",
        time: "الوقت",
        address: "العنوان",
        notes: "ملاحظات شخصية",
        status: "الحالة",
      },
      statuses: {
        planned: "مخطط ليه",
        attended: "حضرت",
        cancelled: "ملغى",
      },
      saveBtn: "احفظ التذكير",
      cancelBtn: "إلغاء",
      empty: "ما كاين حتى تذكير شخصي مسجل دروك.",
      personalBadge: "تذكير شخصي",
    },
  },

  fr: {
    dir: "ltr",
    langName: "Français",
    nav: {
      home: "Accueil",
      chat: "Évaluation",
      result: "Orientation",
      providers: "Trouver un médecin",
      reminders: "Mes demandes & rappels",
    },
    home: {
      greetingAr: "مرحباً! كيف يمكنني مساعدتك اليوم؟",
      greetingFr: "Bonjour ! Comment puis-je vous aider aujourd'hui ?",
      instruction:
        "Décrivez ce que vous ressentez dans vos propres mots, en français, en arabe ou en darija.",
      initialSymptomsNotice:
        "Remarque : l'extraction des symptômes depuis le texte n'est pas intégrée ; les questions ne s'appuient pas encore sur votre description.",
      placeholder:
        "Décrivez vos symptômes ici... (ex. : légère fièvre ou maux de tête)",
      sendBtn: "Envoyer",
      micTooltip: "Saisie vocale (bientôt disponible)",
      micNotice:
        "La reconnaissance vocale sera intégrée prochainement. Vous pouvez écrire votre message.",
      quickExamplesTitle: "Exemples rapides",
    },
    chat: {
      title: "Assistant d'orientation préliminaire",
      subtitle: "Répondez à quelques questions pour nous aider à vous orienter",
      progress: "Question {current}",
      restart: "Nouvelle conversation",
      answers: { yes: "Oui", no: "Non" },
      serviceError: "Impossible de démarrer l’évaluation pour le moment. Réessayez plus tard.",
      needsReview: "L’orientation ne peut pas être déterminée de manière sûre avec les réponses actuelles.",
      micNotice: "Bouton microphone en attente d’intégration vocale.",
      quickExamplesTitle: "Exemples rapides",
      viewOrientationBtn: "Voir le résultat d'orientation",
      followUps: {
        q1: "Je comprends. Depuis combien de temps ressentez-vous ces symptômes, et ont-ils tendance à s'intensifier ?",
        q2: "Merci pour cette précision. Avez-vous des antécédents médicaux ou d'autres signes associés comme des vertiges ou un essoufflement ?",
        done: "Merci pour vos réponses. L'évaluation préliminaire est terminée, vous pouvez consulter votre orientation.",
      },
    },
    result: {
      title: "Résultat de l'orientation préliminaire",
      disclaimer:
        "Avertissement : Ce résultat constitue une orientation préliminaire et ne remplace pas un diagnostic médical.",
      summaryTitle: "Résumé des symptômes décrits",
      needsReview: {
        heading: "Aucune orientation fiable n'a pu être établie",
        description:
          "L'évaluation n'a pas permis d'établir une orientation fiable. Contactez un professionnel de santé si vos symptômes vous inquiètent.",
        continueAssessment: "Revenir à la conversation",
        findProvider: "Rechercher un professionnel de santé",
      },
      orientations: {
        emergency: {
          badge: "Urgence médicale",
          heading: "Veuillez vous rendre immédiatement aux urgences",
          description:
            "Les symptômes décrits nécessitent une évaluation médicale urgente. N'attendez pas un rendez-vous ordinaire.",
          stepsTitle: "Conduite à tenir immédiatement",
          steps: [
            "Rendez-vous directement au service d'urgences médicales le plus proche.",
            "Ne conduisez pas vous-même ; demandez assistance à un proche ou appelez les secours.",
            "Restez au repos en position confortable.",
          ],
          emergencyNumbersTitle: "Numéros d'urgence en Algérie",
          contacts: [
            { label: "Protection Civile", number: "14" },
            { label: "SAMU / Urgences médicales", number: "1021" },
          ],
          noBookingNote:
            "La recherche de rendez-vous ordinaires est désactivée car votre situation requiert une prise en charge urgente.",
        },
        consultation: {
          badge: "Consultation médicale recommandée",
          heading: "Il est conseillé de consulter un médecin",
          description:
            "D'après vos réponses, aucun signe d'urgence vitale immédiate n'est identifié, mais un examen médical est recommandé.",
          suggestedTypeLabel: "Orientation suggérée",
          suggestedTypeValue: "Médecine générale ou spécialiste concerné",
          ctaProviders: "Rechercher un médecin ou un établissement",
        },
        non_urgent: {
          badge: "Orientation non urgente",
          heading: "Informations générales de soins à domicile",
          description:
            "Ces informations générales ne constituent pas un diagnostic et ne remplacent pas un avis médical. Si les symptômes s'aggravent ou vous inquiètent, contactez un professionnel de santé.",
          tipsTitle: "Conseils liés aux symptômes signalés",
          seekHelpTitle: "Quand demander une aide médicale",
          sourcesTitle: "Sources",
          noSpecificGuidance:
            "Aucun conseil documenté spécifique n'est disponible pour les symptômes signalés. S'ils persistent, s'aggravent ou vous inquiètent, contactez un professionnel de santé.",
          ctaOptionalProviders:
            "Parcourir les praticiens disponibles (optionnel)",
        },
      },
      newAssessment: "Nouvelle évaluation",
    },
    providers: {
      title: "Annuaire des médecins et établissements de santé",
      subtitle:
        "Filtrez par nom, wilaya, commune ou spécialité. Seules les données authentiques du jeu de données sont affichées (aucune donnée inventée).",
      workflowBanner:
        "Information importante : Aucune intégration directe n’existe avec les cabinets. L’envoi d’une demande crée uniquement une « demande simulée en attente » et ne constitue pas un rendez-vous confirmé.",
      filters: {
        search: "Recherche par nom ou adresse",
        searchPlaceholder: "Nom du médecin, clinique, quartier...",
        wilaya: "Wilaya",
        allWilayas: "Toutes les wilayas",
        commune: "Commune",
        allCommunes: "Toutes les communes",
        specialty: "Spécialité",
        allSpecialties: "Toutes les spécialités",
        type: "Type d'établissement",
        allTypes: "Tous les types",
        hasPhoneOnly: "Uniquement avec numéro de téléphone",
      },
      resultsCount: "Établissements trouvés : {count}",
      card: {
        unnamed: "Nom non renseigné dans la source",
        specialtyMissing: "Spécialité non renseignée",
        addressMissing: "Adresse non renseignée",
        phoneMissing: "Téléphone non renseigné",
        hoursLabel: "Horaires publiés",
        hoursMissing: "Non renseignés",
        verificationLabel: "Statut source",
        detailsAndSlotsBtn: "Détails & Demande simulée",
        callBtn: "Appeler",
        saveReminderBtn: "Rappel personnel",
      },
      modal: {
        title: "Détails du praticien & Demande simulée",
        simulationWarning:
          "Avertissement : Cette fonctionnalité est une simulation sans connexion au cabinet. Votre demande est enregistrée comme « simulée / en attente » dans votre session et ne vaut pas confirmation réelle.",
        selectDate: "Date souhaitée",
        selectSlot: "Créneau horaire simulé disponible",
        slotBooked: "Réservé (simulé)",
        patientName: "Nom complet du patient",
        patientPhone: "Téléphone du patient",
        notes: "Notes complémentaires (optionnel)",
        submitRequest: "Envoyer une demande simulée (non confirmée)",
        submitting: "Envoi en cours...",
        successBanner:
          "Demande simulée enregistrée (statut : simulée / en attente — non confirmée par l’établissement).",
      },
      empty: "Aucun praticien ne correspond aux filtres sélectionnés.",
    },
    reminders: {
      title: "Mes demandes simulées et rappels personnels",
      subtitle:
        "Suivez vos demandes de rendez-vous simulées associées à votre session sécurisée ainsi que vos rappels personnels.",
      simulatedSectionTitle:
        "Demandes de rendez-vous simulées (liées à votre session)",
      simulatedEmpty: "Aucune demande simulée enregistrée dans cette session.",
      simulatedBadge:
        "Demande simulée en attente (non confirmée par le cabinet)",
      cancelledBadge: "Demande annulée",
      cancelRequestBtn: "Annuler la demande",
      viewDetailsBtn: "Détails",
      personalSectionTitle: "Mes rappels personnels manuels",
      addBtn: "Ajouter un rappel",
      formTitle: "Enregistrer un rappel personnel",
      editTitle: "Modifier le rappel",
      fields: {
        provider: "Médecin ou établissement",
        date: "Date",
        time: "Heure",
        address: "Adresse",
        notes: "Notes personnelles",
        status: "Statut",
      },
      statuses: {
        planned: "Planifié",
        attended: "Honoré",
        cancelled: "Annulé",
      },
      saveBtn: "Enregistrer",
      cancelBtn: "Annuler",
      empty: "Aucun rappel personnel enregistré pour le moment.",
      personalBadge: "Rappel personnel",
    },
  },
};

function getProviderDisplayName(
  provider: BackendProvider,
  fallbackLabel: string,
): string {
  return (
    provider.provider_name ||
    provider.name_fr ||
    provider.name_ar ||
    provider.name_en ||
    `${fallbackLabel} (${provider.provider_id})`
  );
}

const TopNavigation = ({
  t,
  lang,
  setLang,
  activeScreen,
  setActiveScreen,
  badgeCount,
}: {
  t: any;
  lang: LangCode;
  setLang: (l: LangCode) => void;
  activeScreen: string;
  setActiveScreen: (s: string) => void;
  badgeCount: number;
}) => {
  const [menuOpen, setMenuOpen] = useState(false);

  const navItems = [
    { id: "home", label: t.nav.home, icon: Home },
    { id: "chat", label: t.nav.chat, icon: MessageSquare },
    { id: "result", label: t.nav.result, icon: Activity },
    { id: "providers", label: t.nav.providers, icon: Search },
    { id: "reminders", label: t.nav.reminders, icon: Bell, count: badgeCount },
  ];

  return (
    <header className="sticky top-0 z-40 bg-white/95 backdrop-blur-md border-b border-slate-200/80">
      <div className="max-w-6xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-3">
        <button
          onClick={() => setActiveScreen("home")}
          className="flex items-center gap-2.5 text-start focus:outline-none group"
        >
          <div className="w-9 h-9 rounded-xl bg-teal-600 text-white flex items-center justify-center shadow-xs group-hover:bg-teal-700 transition-colors">
            <HeartPulse className="w-5 h-5" />
          </div>
          <span className="font-bold text-slate-900 text-base sm:text-lg tracking-tight">
            {t.dir === "rtl" ? APP_BRAND.nameAr : APP_BRAND.nameFr}
          </span>
        </button>

        <nav className="hidden md:flex items-center gap-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = activeScreen === item.id;
            return (
              <button
                key={item.id}
                onClick={() => setActiveScreen(item.id)}
                className={`flex items-center gap-1.5 px-3.5 py-2 rounded-xl text-sm font-medium transition-colors ${
                  active
                    ? "bg-teal-50 text-teal-700 font-semibold"
                    : "text-slate-600 hover:text-slate-900 hover:bg-slate-100/80"
                }`}
              >
                <Icon className="w-4 h-4" />
                <span>{item.label}</span>
                {item.count !== undefined && item.count > 0 && (
                  <span className="px-1.5 py-0.2 text-xs rounded-full bg-teal-600 text-white font-semibold">
                    {item.count}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        <div className="flex items-center gap-2">
          {activeScreen !== "home" && (
            <div className="flex items-center gap-1 bg-slate-100 p-1 rounded-xl border border-slate-200/70">
              {(
                [
                  { code: "ar", label: "عربي" },
                  { code: "dz", label: "دارجة" },
                  { code: "fr", label: "FR" },
                ] as const
              ).map((l) => (
                <button
                  key={l.code}
                  onClick={() => setLang(l.code)}
                  className={`px-2 py-1 rounded-lg text-xs font-semibold transition-colors ${
                    lang === l.code
                      ? "bg-white text-teal-700 shadow-2xs"
                      : "text-slate-500 hover:text-slate-800"
                  }`}
                >
                  {l.label}
                </button>
              ))}
            </div>
          )}

          <button
            onClick={() => setMenuOpen(!menuOpen)}
            className="md:hidden p-2 rounded-xl text-slate-600 hover:bg-slate-100 border border-slate-200"
            aria-label="Menu"
          >
            {menuOpen ? (
              <X className="w-5 h-5" />
            ) : (
              <Menu className="w-5 h-5" />
            )}
          </button>
        </div>
      </div>

      {menuOpen && (
        <div className="md:hidden bg-white border-t border-slate-200 px-4 py-3 space-y-1 shadow-md">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = activeScreen === item.id;
            return (
              <button
                key={item.id}
                onClick={() => {
                  setActiveScreen(item.id);
                  setMenuOpen(false);
                }}
                className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-xl text-sm font-medium ${
                  active
                    ? "bg-teal-50 text-teal-700 font-semibold"
                    : "text-slate-700 hover:bg-slate-50"
                }`}
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="w-4 h-4" />
                  {item.label}
                </span>
                {item.count !== undefined && item.count > 0 && (
                  <span className="px-2 py-0.5 text-xs rounded-full bg-teal-600 text-white">
                    {item.count}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      )}
    </header>
  );
};

const QuickExamplesBar = ({
  title,
  lang,
  onSelectExample,
}: {
  title: string;
  lang: LangCode;
  onSelectExample: (text: string) => void;
}) => (
  <div className="space-y-2.5">
    <p className="text-xs font-medium text-slate-500">{title}</p>
    <div className="flex flex-wrap gap-2">
      {QUICK_EXAMPLES[lang].map((exampleText) => (
        <button
          key={exampleText}
          type="button"
          dir={lang === "fr" ? "ltr" : "rtl"}
          onClick={() => onSelectExample(exampleText)}
          className="px-3.5 py-2 rounded-full bg-white hover:bg-teal-50/80 text-slate-700 hover:text-teal-800 border border-slate-200/90 hover:border-teal-300 text-xs sm:text-sm font-medium shadow-2xs transition-all cursor-pointer"
        >
          {exampleText}
        </button>
      ))}
    </div>
  </div>
);

const HomeScreen = ({
  t,
  lang,
  onStartConversation,
}: {
  t: any;
  lang: LangCode;
  onStartConversation: (msg: string, symptoms?: string[]) => void;
}) => {
  const [message, setMessage] = useState("");
  const [micToast, setMicToast] = useState(false);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!message.trim()) return;
    onStartConversation(message.trim());
  };

  return (
    <div className="max-w-3xl mx-auto px-4 sm:px-6 py-10 sm:py-16 flex flex-col justify-center min-h-[calc(100vh-4rem)]">
      <div className="space-y-8">
        <div className="text-center space-y-3">
          <div className="w-14 h-14 rounded-2xl bg-teal-50 text-teal-600 border border-teal-100 flex items-center justify-center mx-auto mb-4 shadow-2xs">
            <HeartPulse className="w-7 h-7" />
          </div>

          <h1
            dir="rtl"
            className="text-2xl sm:text-3xl font-bold text-slate-900 tracking-tight"
          >
            {t.home.greetingAr}
          </h1>
          <p
            dir="ltr"
            className="text-lg sm:text-xl font-medium text-slate-600"
          >
            {t.home.greetingFr}
          </p>

          <p className="text-sm sm:text-base text-slate-500 max-w-xl mx-auto pt-2 leading-relaxed">
            {t.home.instruction}
          </p>
          <p className="text-xs text-amber-800 max-w-xl mx-auto">
            {t.home.initialSymptomsNotice}
          </p>
        </div>

        <form
          onSubmit={handleSubmit}
          className="bg-white rounded-3xl border border-slate-200/90 shadow-sm p-4 sm:p-5 space-y-4 focus-within:border-teal-400 focus-within:ring-4 focus-within:ring-teal-500/10 transition-all"
        >
          <textarea
            rows={4}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            placeholder={t.home.placeholder}
            className="w-full resize-none border-0 bg-transparent text-slate-900 placeholder:text-slate-400 text-base sm:text-lg focus:outline-none leading-relaxed"
          />

          {micToast && (
            <div className="px-3.5 py-2 rounded-xl bg-slate-100 text-slate-700 text-xs font-medium flex items-center justify-between">
              <span>{t.home.micNotice}</span>
              <button
                type="button"
                onClick={() => setMicToast(false)}
                className="text-slate-500 hover:text-slate-800"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          )}

          <div className="flex items-center justify-between pt-2 border-t border-slate-100">
            <button
              type="button"
              onClick={() => setMicToast((prev) => !prev)}
              title={t.home.micTooltip}
              className="inline-flex items-center gap-2 px-3.5 py-2.5 rounded-xl bg-slate-50 hover:bg-slate-100 text-slate-600 border border-slate-200/80 text-xs sm:text-sm font-medium transition-colors"
            >
              <Mic className="w-4 h-4 text-teal-600" />
              <span className="hidden sm:inline">Audio</span>
            </button>

            <button
              type="submit"
              disabled={!message.trim()}
              className="inline-flex items-center gap-2 px-6 py-3 rounded-2xl bg-teal-600 hover:bg-teal-700 disabled:bg-slate-200 disabled:text-slate-400 text-white font-semibold text-sm sm:text-base shadow-sm transition-all cursor-pointer disabled:cursor-not-allowed"
            >
              <span>{t.home.sendBtn}</span>
              <Send
                className={`w-4 h-4 ${t.dir === "rtl" ? "rotate-180" : ""}`}
              />
            </button>
          </div>
        </form>

        <div className="pt-1">
          <QuickExamplesBar
            title={t.home.quickExamplesTitle}
            lang={lang}
            onSelectExample={(promptText) => onStartConversation(promptText)}
          />
        </div>
      </div>
    </div>
  );
};

const ChatbotScreen = ({
  t,
  lang,
  messages,
  questionStep,
  turnStatus,
  isLoading,
  onSendMessage,
  onStartNewChat,
  onViewResult,
}: {
  t: any;
  lang: LangCode;
  messages: Array<{ id: string; sender: "user" | "bot"; text: string }>;
  questionStep: number;
  turnStatus: TriageTurnResponse["status"] | null;
  isLoading: boolean;
  onSendMessage: (label: string, value: "yes" | "no") => void;
  onStartNewChat: (msg?: string, symptoms?: string[]) => void;
  onViewResult: () => void;
}) => {
  const [micToast, setMicToast] = useState(false);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const isRtl = t.dir === "rtl";

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const isAssessmentFinished =
    turnStatus === "complete" || turnStatus === "needs_review";

  return (
    <div className="max-w-3xl mx-auto px-4 sm:px-6 py-6 sm:py-8">
      <div className="bg-white rounded-3xl border border-slate-200/90 shadow-sm overflow-hidden flex flex-col min-h-[580px]">
        <div className="px-5 py-4 bg-slate-50/90 border-b border-slate-200/80 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-teal-600 text-white flex items-center justify-center">
              <MessageSquare className="w-5 h-5" />
            </div>
            <div>
              <h1 className="font-bold text-slate-900 text-base sm:text-lg">
                {t.chat.title}
              </h1>
              <p className="text-xs text-slate-500">{t.chat.subtitle}</p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <span className="px-3 py-1 rounded-full bg-teal-50 text-teal-800 border border-teal-200 text-xs font-semibold">
              {t.chat.progress.replace("{current}", String(questionStep))}
            </span>
            <button
              type="button"
              onClick={() => onStartNewChat("")}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white hover:bg-slate-100 text-slate-600 border border-slate-200 text-xs font-semibold transition-colors"
            >
              <RefreshCw className="w-3.5 h-3.5" />
              <span>{t.chat.restart}</span>
            </button>
          </div>
        </div>

        <div className="flex-1 p-4 sm:p-6 space-y-4 overflow-y-auto bg-slate-50/30">
          {messages.map((msg) => {
            const isUser = msg.sender === "user";
            return (
              <div
                key={msg.id}
                className={`flex items-end gap-2.5 ${isUser ? "justify-end" : "justify-start"}`}
              >
                {!isUser && (
                  <div className="w-8 h-8 rounded-full bg-teal-100 text-teal-700 flex items-center justify-center shrink-0">
                    <HeartPulse className="w-4 h-4" />
                  </div>
                )}

                <div
                  className={`max-w-[82%] sm:max-w-[75%] rounded-2xl px-4 py-3 text-sm sm:text-base leading-relaxed shadow-2xs ${
                    isUser
                      ? "bg-teal-600 text-white rounded-be-none"
                      : "bg-white text-slate-800 border border-slate-200/80 rounded-bs-none"
                  }`}
                >
                  {msg.text}
                </div>

                {isUser && (
                  <div className="w-8 h-8 rounded-full bg-slate-200 text-slate-700 flex items-center justify-center shrink-0">
                    <User className="w-4 h-4" />
                  </div>
                )}
              </div>
            );
          })}

          {isAssessmentFinished && (
            <div className="pt-2">
              <div className="p-4 rounded-2xl bg-teal-50/90 border border-teal-200 flex flex-col sm:flex-row items-center justify-between gap-3">
                <div className="flex items-center gap-2.5 text-teal-900 text-sm font-medium">
                  <CheckCircle2 className="w-5 h-5 text-teal-600 shrink-0" />
                  <span>
                    {turnStatus === "complete"
                      ? t.chat.followUps.done
                      : t.chat.needsReview}
                  </span>
                </div>
                {turnStatus === "complete" && (
                  <button
                    type="button"
                    onClick={onViewResult}
                    className="w-full sm:w-auto shrink-0 inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-semibold text-sm shadow-xs transition-colors"
                  >
                    <span>{t.chat.viewOrientationBtn}</span>
                    {isRtl ? (
                      <ArrowLeft className="w-4 h-4" />
                    ) : (
                      <ArrowRight className="w-4 h-4" />
                    )}
                  </button>
                )}
              </div>
            </div>
          )}

          <div ref={bottomRef} />
        </div>

        <div className="px-4 sm:px-5 py-3 bg-slate-50 border-t border-slate-200/70">
          <QuickExamplesBar
            title={t.chat.quickExamplesTitle}
            lang={lang}
            onSelectExample={(promptText) => onStartNewChat(promptText)}
          />
        </div>

        {micToast && (
          <div className="px-4 py-2 bg-slate-100 border-t border-slate-200 text-slate-700 text-xs flex items-center justify-between">
            <span>{t.chat.micNotice}</span>
            <button onClick={() => setMicToast(false)}>
              <X className="w-4 h-4" />
            </button>
          </div>
        )}

        <div className="p-3.5 sm:p-4 bg-white border-t border-slate-200 flex items-center gap-2">
          <button
            type="button"
            onClick={() => setMicToast((prev) => !prev)}
            className="p-3 rounded-xl bg-slate-50 hover:bg-slate-100 border border-slate-200 text-slate-600 shrink-0"
            aria-label="Voice input placeholder"
          >
            <Mic className="w-5 h-5 text-teal-600" />
          </button>
          {turnStatus === "question" && (
            <div className="flex flex-1 justify-end gap-2">
              {(["yes", "no"] as const).map((value) => (
                <button
                  key={value}
                  type="button"
                  disabled={isLoading}
                  onClick={() => onSendMessage(t.chat.answers[value], value)}
                  className="px-6 py-3 rounded-xl bg-teal-600 hover:bg-teal-700 disabled:bg-slate-200 disabled:text-slate-400 text-white font-semibold text-sm transition-colors"
                >
                  {t.chat.answers[value]}
                </button>
              ))}
            </div>
          )}
          {isLoading && <Loader2 className="w-5 h-5 animate-spin text-teal-600" />}
        </div>
      </div>
    </div>
  );
};

const TriageResultScreen = ({
  t,
  orientation,
  userMessages,
  selfCareGuidance,
  onContinueAssessment,
  onDiscoverProviders,
  onStartNewAssessment,
}: {
  t: any;
  orientation: "emergency" | "consultation" | "non_urgent" | "needs_review";
  userMessages: string[];
  selfCareGuidance: SelfCareGuidance[];
  onContinueAssessment: () => void;
  onDiscoverProviders: () => void;
  onStartNewAssessment: () => void;
}) => {
  const isRtl = t.dir === "rtl";

  return (
    <div className="max-w-3xl mx-auto px-4 sm:px-6 py-8 sm:py-10 space-y-6">
      <h1 className="text-2xl sm:text-3xl font-bold text-slate-900">
        {t.result.title}
      </h1>

      {orientation === "emergency" && (
        <div className="rounded-3xl border-2 border-rose-500 bg-white shadow-md overflow-hidden">
          <div className="bg-rose-600 text-white px-6 py-4 flex items-center gap-3">
            <ShieldAlert className="w-6 h-6 shrink-0" />
            <span className="font-bold text-sm sm:text-base">
              {t.result.orientations.emergency.badge}
            </span>
          </div>

          <div className="p-6 sm:p-8 space-y-6">
            <div className="space-y-2">
              <h2 className="text-xl sm:text-2xl font-bold text-rose-950">
                {t.result.orientations.emergency.heading}
              </h2>
              <p className="text-slate-700 text-sm sm:text-base leading-relaxed">
                {t.result.orientations.emergency.description}
              </p>
            </div>

            <div className="p-5 rounded-2xl bg-rose-50 border border-rose-200 space-y-3">
              <h3 className="font-bold text-rose-900 flex items-center gap-2 text-sm sm:text-base">
                <AlertTriangle className="w-5 h-5 text-rose-600" />
                <span>{t.result.orientations.emergency.stepsTitle}</span>
              </h3>
              <ul className="space-y-2 text-sm text-rose-950">
                {t.result.orientations.emergency.steps.map(
                  (step: string, i: number) => (
                    <li key={i} className="flex items-start gap-2.5">
                      <span className="w-5 h-5 rounded-full bg-rose-600 text-white text-xs font-bold flex items-center justify-center shrink-0 mt-0.5">
                        {i + 1}
                      </span>
                      <span>{step}</span>
                    </li>
                  ),
                )}
              </ul>
            </div>

            <div className="space-y-2.5">
              <h3 className="text-sm font-bold text-slate-800">
                {t.result.orientations.emergency.emergencyNumbersTitle}
              </h3>
              <div className="grid sm:grid-cols-2 gap-3">
                {t.result.orientations.emergency.contacts.map(
                  (c: any, i: number) => (
                    <a
                      key={i}
                      href={`tel:${c.number}`}
                      className="p-4 rounded-2xl bg-slate-900 hover:bg-slate-800 text-white flex items-center justify-between transition-colors"
                    >
                      <div>
                        <p className="text-xs text-slate-400">{c.label}</p>
                        <p className="text-xl font-bold text-rose-400 mt-0.5">
                          {c.number}
                        </p>
                      </div>
                      <PhoneCall className="w-5 h-5 text-rose-400" />
                    </a>
                  ),
                )}
              </div>
            </div>

            <p className="text-xs text-slate-500 bg-slate-100 p-3.5 rounded-xl">
              {t.result.orientations.emergency.noBookingNote}
            </p>
          </div>
        </div>
      )}

      {orientation === "needs_review" && (
        <div className="rounded-3xl border border-amber-200 bg-white shadow-sm overflow-hidden">
          <div className="bg-amber-50 border-b border-amber-100 px-6 py-3.5 flex items-center gap-2 text-amber-900">
            <AlertTriangle className="w-5 h-5 text-amber-600" />
            <span className="font-bold text-sm">
              {t.chat.needsReview}
            </span>
          </div>
          <div className="p-6 sm:p-8 space-y-4">
            <h2 className="text-xl sm:text-2xl font-bold text-slate-900">
              {t.result.needsReview.heading}
            </h2>
            <p className="text-slate-600 text-sm sm:text-base leading-relaxed">
              {t.result.needsReview.description}
            </p>
            <div className="flex flex-col sm:flex-row gap-3">
              <button
                type="button"
                onClick={onContinueAssessment}
                className="inline-flex items-center justify-center gap-2 px-5 py-3 rounded-2xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-semibold text-sm transition-colors"
              >
                {t.result.needsReview.continueAssessment}
              </button>
              <button
                type="button"
                onClick={onDiscoverProviders}
                className="inline-flex items-center justify-center gap-2 px-5 py-3 rounded-2xl bg-teal-600 hover:bg-teal-700 text-white font-semibold text-sm transition-colors"
              >
                {t.result.needsReview.findProvider}
              </button>
            </div>
          </div>
        </div>
      )}

      {orientation === "consultation" && (
        <div className="rounded-3xl border border-teal-200 bg-white shadow-sm overflow-hidden">
          <div className="bg-teal-50 border-b border-teal-100 px-6 py-3.5 flex items-center gap-2 text-teal-800">
            <Stethoscope className="w-5 h-5 text-teal-600" />
            <span className="font-bold text-sm">
              {t.result.orientations.consultation.badge}
            </span>
          </div>

          <div className="p-6 sm:p-8 space-y-6">
            <div className="space-y-2">
              <h2 className="text-xl sm:text-2xl font-bold text-slate-900">
                {t.result.orientations.consultation.heading}
              </h2>
              <p className="text-slate-600 text-sm sm:text-base leading-relaxed">
                {t.result.orientations.consultation.description}
              </p>
            </div>

            <div className="p-4 rounded-2xl bg-slate-50 border border-slate-200/80">
              <p className="text-xs text-slate-500">
                {t.result.orientations.consultation.suggestedTypeLabel}
              </p>
              <p className="text-base font-bold text-teal-800 mt-1">
                {t.result.orientations.consultation.suggestedTypeValue}
              </p>
            </div>

            <div className="flex flex-col sm:flex-row gap-3 pt-1">
              <button
                type="button"
                onClick={onDiscoverProviders}
                className="inline-flex items-center justify-center gap-2 px-6 py-3.5 rounded-2xl bg-teal-600 hover:bg-teal-700 text-white font-semibold text-sm sm:text-base shadow-sm transition-colors"
              >
                <Search className="w-5 h-5" />
                <span>{t.result.orientations.consultation.ctaProviders}</span>
                {isRtl ? (
                  <ArrowLeft className="w-4 h-4" />
                ) : (
                  <ArrowRight className="w-4 h-4" />
                )}
              </button>

              <button
                type="button"
                onClick={onStartNewAssessment}
                className="inline-flex items-center justify-center gap-2 px-5 py-3.5 rounded-2xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium text-sm transition-colors"
              >
                <RefreshCw className="w-4 h-4" />
                <span>{t.result.newAssessment}</span>
              </button>
            </div>
          </div>
        </div>
      )}

      {orientation === "non_urgent" && (
        <div className="rounded-3xl border border-emerald-200 bg-white shadow-sm overflow-hidden">
          <div className="bg-emerald-50 border-b border-emerald-100 px-6 py-3.5 flex items-center gap-2 text-emerald-800">
            <CheckCircle2 className="w-5 h-5 text-emerald-600" />
            <span className="font-bold text-sm">
              {t.result.orientations.non_urgent.badge}
            </span>
          </div>

          <div className="p-6 sm:p-8 space-y-6">
            <div className="space-y-2">
              <h2 className="text-xl sm:text-2xl font-bold text-slate-900">
                {t.result.orientations.non_urgent.heading}
              </h2>
              <p className="text-slate-600 text-sm sm:text-base leading-relaxed">
                {t.result.orientations.non_urgent.description}
              </p>
            </div>

            <div className="p-5 rounded-2xl bg-slate-50 border border-slate-200/80 space-y-5">
              <h3 className="font-bold text-slate-800 text-sm">
                {t.result.orientations.non_urgent.tipsTitle}
              </h3>
              {selfCareGuidance.length > 0 ? (
                selfCareGuidance.map((guidance) => (
                  <section key={guidance.id} className="space-y-3">
                    <h4 className="font-semibold text-slate-800">
                      {guidance.title}
                    </h4>
                    <ul className="space-y-2 text-sm text-slate-700">
                      {guidance.advice.map((item, index) => (
                        <li key={index} className="flex items-start gap-2">
                          <Check className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                          <span>{item}</span>
                        </li>
                      ))}
                    </ul>
                    {guidance.seek_help.length > 0 && (
                      <div className="space-y-2">
                        <h5 className="font-semibold text-amber-900 text-sm">
                          {t.result.orientations.non_urgent.seekHelpTitle}
                        </h5>
                        <ul className="space-y-2 text-sm text-slate-700">
                          {guidance.seek_help.map((item, index) => (
                            <li key={index} className="flex items-start gap-2">
                              <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                              <span>{item}</span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    <div className="space-y-1">
                      <h5 className="font-semibold text-slate-700 text-xs">
                        {t.result.orientations.non_urgent.sourcesTitle}
                      </h5>
                      <ul className="space-y-1 text-xs">
                        {guidance.sources.map((source) => (
                          <li key={source.id}>
                            <a
                              href={source.url}
                              target="_blank"
                              rel="noreferrer"
                              className="text-teal-700 underline underline-offset-2"
                            >
                              {source.organization}: {source.title}
                            </a>
                          </li>
                        ))}
                      </ul>
                    </div>
                  </section>
                ))
              ) : (
                <p className="text-sm text-slate-700">
                  {t.result.orientations.non_urgent.noSpecificGuidance}
                </p>
              )}
            </div>

            <div className="flex flex-col sm:flex-row gap-3">
              <button
                type="button"
                onClick={onDiscoverProviders}
                className="inline-flex items-center justify-center gap-2 px-5 py-3 rounded-2xl bg-teal-600 hover:bg-teal-700 text-white font-semibold text-sm transition-colors"
              >
                <Search className="w-4 h-4" />
                <span>
                  {t.result.orientations.non_urgent.ctaOptionalProviders}
                </span>
              </button>

              <button
                type="button"
                onClick={onStartNewAssessment}
                className="inline-flex items-center justify-center gap-2 px-5 py-3 rounded-2xl bg-slate-100 hover:bg-slate-200 text-slate-700 font-medium text-sm transition-colors"
              >
                <RefreshCw className="w-4 h-4" />
                <span>{t.result.newAssessment}</span>
              </button>
            </div>
          </div>
        </div>
      )}

      <div className="bg-white rounded-2xl p-5 border border-slate-200/80 space-y-3">
        <h3 className="text-sm font-bold text-slate-800">
          {t.result.summaryTitle}
        </h3>
        <div className="flex flex-wrap gap-2">
          {userMessages.map((m, idx) => (
            <span
              key={idx}
              className="px-3 py-1.5 rounded-xl bg-slate-100 text-slate-700 text-xs sm:text-sm"
            >
              “{m}”
            </span>
          ))}
        </div>
        <p className="text-xs text-slate-500 pt-1 flex items-start gap-1.5">
          <Info className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
          <span>{t.result.disclaimer}</span>
        </p>
      </div>
    </div>
  );
};

const ProviderDiscoveryScreen = ({
  t,
  onLogReminderFromProvider,
  onSimulatedRequestCreated,
}: {
  t: any;
  onLogReminderFromProvider: (provider: BackendProvider) => void;
  onSimulatedRequestCreated: () => void;
}) => {
  const [filterOptions, setFilterOptions] = useState<FilterOptionsResponse>({
    wilayas: [],
    communes: [],
    specialties: [],
    types: [],
  });
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedWilaya, setSelectedWilaya] = useState("");
  const [selectedCommune, setSelectedCommune] = useState("");
  const [selectedSpecialty, setSelectedSpecialty] = useState("");
  const [selectedType, setSelectedType] = useState("");
  const [hasPhoneOnly, setHasPhoneOnly] = useState(false);

  const [providers, setProviders] = useState<BackendProvider[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  // Provider detail + simulated slot modal state
  const [activeProvider, setActiveProvider] = useState<BackendProvider | null>(
    null,
  );
  const [selectedDate, setSelectedDate] = useState("2026-12-20");
  const [slots, setSlots] = useState<SimulatedSlot[]>([]);
  const [slotsLoading, setSlotsLoading] = useState(false);
  const [selectedTime, setSelectedTime] = useState("");
  const [patientName, setPatientName] = useState("");
  const [patientPhone, setPatientPhone] = useState("");
  const [requestNotes, setRequestNotes] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [modalError, setModalError] = useState<string | null>(null);
  const [modalSuccess, setModalSuccess] =
    useState<SimulatedAppointmentRequest | null>(null);

  useEffect(() => {
    fetchFilterOptions()
      .then(setFilterOptions)
      .catch(() => {
        // Keep empty filter lists if backend is unreachable
      });
  }, []);

  const loadProviders = useCallback(async () => {
    setLoading(true);
    setErrorMsg(null);
    try {
      const data = await searchProviders({
        q: searchQuery || undefined,
        wilaya: selectedWilaya || undefined,
        commune: selectedCommune || undefined,
        specialty: selectedSpecialty || undefined,
        provider_type: selectedType || undefined,
        has_phone: hasPhoneOnly,
        limit: 40,
        offset: 0,
      });
      setProviders(data.items);
      setTotalCount(data.total);
    } catch (err: any) {
      setErrorMsg(err.message || "Unable to load providers");
    } finally {
      setLoading(false);
    }
  }, [
    searchQuery,
    selectedWilaya,
    selectedCommune,
    selectedSpecialty,
    selectedType,
    hasPhoneOnly,
  ]);

  useEffect(() => {
    const timer = setTimeout(() => {
      loadProviders();
    }, 200);
    return () => clearTimeout(timer);
  }, [loadProviders]);

  const loadSlotsForProvider = async (providerId: number, dateStr: string) => {
    setSlotsLoading(true);
    setModalError(null);
    try {
      const res = await fetchProviderSimulatedSlots(providerId, dateStr);
      setSlots(res.slots);
      const firstAvail = res.slots.find((s) => s.available);
      setSelectedTime(firstAvail ? firstAvail.time : "");
    } catch (err: any) {
      setModalError(err.message || "Unable to load simulated slots");
    } finally {
      setSlotsLoading(false);
    }
  };

  const openProviderModal = async (provider: BackendProvider) => {
    setActiveProvider(provider);
    setModalError(null);
    setModalSuccess(null);
    try {
      const freshDetail = await fetchProviderDetail(provider.id);
      setActiveProvider(freshDetail);
      await loadSlotsForProvider(freshDetail.id, selectedDate);
    } catch {
      await loadSlotsForProvider(provider.id, selectedDate);
    }
  };

  const handleDateChange = async (newDate: string) => {
    setSelectedDate(newDate);
    if (activeProvider) {
      await loadSlotsForProvider(activeProvider.id, newDate);
    }
  };

  const handleSubmitSimulatedRequest = async (e: React.FormEvent) => {
    e.preventDefault();
    if (
      !activeProvider ||
      !selectedTime ||
      !patientName.trim() ||
      !patientPhone.trim()
    )
      return;

    setSubmitting(true);
    setModalError(null);
    try {
      const created = await submitSimulatedAppointmentRequest({
        provider_id: activeProvider.id,
        patient_name: patientName.trim(),
        patient_phone: patientPhone.trim(),
        requested_date: selectedDate,
        requested_time: selectedTime,
        notes: requestNotes.trim() || undefined,
      });
      setModalSuccess(created);
      await loadSlotsForProvider(activeProvider.id, selectedDate);
      onSimulatedRequestCreated();
    } catch (err: any) {
      setModalError(
        err.message || "Failed to submit simulated appointment request",
      );
      await loadSlotsForProvider(activeProvider.id, selectedDate);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-5xl mx-auto px-4 sm:px-6 py-6 sm:py-10 space-y-6">
      <div className="space-y-1.5">
        <h1 className="text-2xl sm:text-3xl font-bold text-slate-900">
          {t.providers.title}
        </h1>
        <p className="text-sm sm:text-base text-slate-600">
          {t.providers.subtitle}
        </p>
      </div>

      {/* Honest Simulation Disclosure Banner */}
      <div className="p-4 rounded-2xl bg-amber-50 border border-amber-200 text-amber-950 text-xs sm:text-sm flex items-start gap-3">
        <AlertTriangle className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
        <span>{t.providers.workflowBanner}</span>
      </div>

      {/* Search & Filter Controls */}
      <div className="bg-white rounded-2xl p-4 sm:p-5 border border-slate-200/90 shadow-2xs space-y-3.5">
        <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
          <div className="lg:col-span-2">
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">
              {t.providers.filters.search}
            </label>
            <div className="relative">
              <Search className="w-4 h-4 text-slate-400 absolute top-3 start-3" />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder={t.providers.filters.searchPlaceholder}
                className="w-full ps-9 pe-3 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm text-slate-900 focus:border-teal-500 outline-none"
              />
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">
              {t.providers.filters.wilaya}
            </label>
            <select
              value={selectedWilaya}
              onChange={(e) => setSelectedWilaya(e.target.value)}
              className="w-full px-3 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm text-slate-900 focus:border-teal-500 outline-none"
            >
              <option value="">{t.providers.filters.allWilayas}</option>
              {filterOptions.wilayas.map((w) => (
                <option key={`${w.code}-${w.name}`} value={w.name}>
                  {w.code ? `${w.code} - ${w.name}` : w.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">
              {t.providers.filters.commune}
            </label>
            <select
              value={selectedCommune}
              onChange={(e) => setSelectedCommune(e.target.value)}
              className="w-full px-3 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm text-slate-900 focus:border-teal-500 outline-none"
            >
              <option value="">{t.providers.filters.allCommunes}</option>
              {filterOptions.communes.map((c) => (
                <option key={c} value={c}>
                  {c}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">
              {t.providers.filters.specialty}
            </label>
            <select
              value={selectedSpecialty}
              onChange={(e) => setSelectedSpecialty(e.target.value)}
              className="w-full px-3 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm text-slate-900 focus:border-teal-500 outline-none"
            >
              <option value="">{t.providers.filters.allSpecialties}</option>
              {filterOptions.specialties.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-600 mb-1.5">
              {t.providers.filters.type}
            </label>
            <select
              value={selectedType}
              onChange={(e) => setSelectedType(e.target.value)}
              className="w-full px-3 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm text-slate-900 focus:border-teal-500 outline-none"
            >
              <option value="">{t.providers.filters.allTypes}</option>
              {filterOptions.types.map((pt) => (
                <option key={pt} value={pt}>
                  {pt}
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-2 flex items-end pb-1.5">
            <label className="inline-flex items-center gap-2 text-xs sm:text-sm text-slate-700 cursor-pointer">
              <input
                type="checkbox"
                checked={hasPhoneOnly}
                onChange={(e) => setHasPhoneOnly(e.target.checked)}
                className="rounded border-slate-300 text-teal-600 focus:ring-teal-500"
              />
              <span>{t.providers.filters.hasPhoneOnly}</span>
            </label>
          </div>
        </div>

        <div className="pt-2 border-t border-slate-100 flex items-center justify-between text-xs text-slate-500">
          <span>
            {t.providers.resultsCount.replace("{count}", String(totalCount))}
          </span>
          {loading && (
            <Loader2 className="w-4 h-4 animate-spin text-teal-600" />
          )}
        </div>
      </div>

      {errorMsg && (
        <div className="p-4 rounded-2xl bg-rose-50 border border-rose-200 text-rose-800 text-sm">
          {errorMsg}
        </div>
      )}

      {!loading && providers.length === 0 ? (
        <div className="bg-white rounded-3xl p-10 border border-slate-200/80 text-center text-slate-500">
          {t.providers.empty}
        </div>
      ) : (
        <div className="grid md:grid-cols-2 gap-4">
          {providers.map((provider) => {
            const displayName = getProviderDisplayName(
              provider,
              t.providers.card.unnamed,
            );
            const locationParts = [
              provider.address,
              provider.commune,
              provider.wilaya_code && provider.wilaya
                ? `${provider.wilaya_code} - ${provider.wilaya}`
                : provider.wilaya,
            ].filter(Boolean);

            return (
              <div
                key={provider.id}
                className="bg-white rounded-2xl p-5 sm:p-6 border border-slate-200/90 shadow-2xs hover:shadow-md transition-shadow flex flex-col justify-between space-y-5"
              >
                <div className="space-y-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="px-2.5 py-1 rounded-lg bg-teal-50 text-teal-800 border border-teal-200/80 text-xs font-semibold">
                      {provider.specialty || t.providers.card.specialtyMissing}
                    </span>
                    {provider.provider_type && (
                      <span className="px-2.5 py-1 rounded-lg bg-slate-100 text-slate-700 text-xs font-medium">
                        {provider.provider_type}
                      </span>
                    )}
                    <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-500 font-mono text-[11px]">
                      {provider.provider_id}
                    </span>
                  </div>

                  <div>
                    <h2 className="font-bold text-slate-900 text-base sm:text-lg">
                      {displayName}
                    </h2>
                    <p className="text-xs sm:text-sm text-slate-600 mt-1 flex items-start gap-1.5">
                      <MapPin className="w-4 h-4 text-slate-400 shrink-0 mt-0.5" />
                      <span>
                        {locationParts.length > 0
                          ? locationParts.join(", ")
                          : t.providers.card.addressMissing}
                      </span>
                    </p>
                  </div>

                  <div className="p-3.5 rounded-xl bg-slate-50/90 border border-slate-200/70 space-y-2 text-xs">
                    <div className="flex items-start justify-between gap-2">
                      <span className="text-slate-500 flex items-center gap-1.5">
                        <Clock className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                        {t.providers.card.hoursLabel}:
                      </span>
                      <span className="font-medium text-slate-700 text-end">
                        {provider.opening_hours ||
                          t.providers.card.hoursMissing}
                      </span>
                    </div>

                    <div className="flex items-center justify-between gap-2 pt-1 border-t border-slate-200/60">
                      <span className="text-slate-500 flex items-center gap-1.5">
                        <Phone className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                        {t.providers.card.callBtn}:
                      </span>
                      <span
                        dir="ltr"
                        className="font-mono font-semibold text-slate-800"
                      >
                        {provider.phone || t.providers.card.phoneMissing}
                      </span>
                    </div>
                  </div>
                </div>

                <div className="flex flex-wrap gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => openProviderModal(provider)}
                    className="flex-1 inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white font-semibold text-xs sm:text-sm transition-colors cursor-pointer"
                  >
                    <Calendar className="w-4 h-4" />
                    <span>{t.providers.card.detailsAndSlotsBtn}</span>
                  </button>

                  {provider.phone && (
                    <a
                      href={`tel:${provider.phone.replace(/\s+/g, "")}`}
                      className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 font-medium text-xs transition-colors"
                    >
                      <Phone className="w-3.5 h-3.5 text-teal-700" />
                      <span>{t.providers.card.callBtn}</span>
                    </a>
                  )}

                  <button
                    type="button"
                    onClick={() => onLogReminderFromProvider(provider)}
                    className="inline-flex items-center justify-center gap-1.5 px-3.5 py-2.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 font-medium text-xs transition-colors cursor-pointer"
                  >
                    <Bell className="w-3.5 h-3.5 text-teal-700" />
                    <span>{t.providers.card.saveReminderBtn}</span>
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Provider Details & Simulated Appointment Request Modal */}
      {activeProvider && (
        <div className="fixed inset-0 z-50 bg-slate-900/50 backdrop-blur-xs flex items-center justify-center p-4 overflow-y-auto">
          <div className="bg-white rounded-3xl max-w-xl w-full p-6 shadow-xl border border-slate-200 space-y-5 my-8">
            <div className="flex items-start justify-between gap-3 border-b border-slate-100 pb-3">
              <div>
                <span className="inline-block px-2.5 py-0.5 rounded-full bg-amber-100 text-amber-900 text-[11px] font-bold mb-1">
                  SIMULATION / NON CONFIRMÉ
                </span>
                <h3 className="font-bold text-slate-900 text-lg">
                  {getProviderDisplayName(
                    activeProvider,
                    t.providers.card.unnamed,
                  )}
                </h3>
                <p className="text-xs text-slate-500 mt-0.5">
                  {[
                    activeProvider.specialty,
                    activeProvider.commune,
                    activeProvider.wilaya,
                  ]
                    .filter(Boolean)
                    .join(" • ") || activeProvider.provider_id}
                </p>
              </div>
              <button
                onClick={() => setActiveProvider(null)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-slate-700"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="p-3.5 rounded-2xl bg-amber-50 border border-amber-200 text-amber-950 text-xs leading-relaxed flex items-start gap-2.5">
              <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
              <span>{t.providers.modal.simulationWarning}</span>
            </div>

            {/* Authentic Provider Metadata */}
            <div className="grid grid-cols-2 gap-2.5 text-xs bg-slate-50 p-3.5 rounded-2xl border border-slate-200/70">
              <div>
                <span className="text-slate-400 block">
                  {t.providers.card.callBtn}
                </span>
                <span
                  dir="ltr"
                  className="font-mono font-semibold text-slate-800"
                >
                  {activeProvider.phone || t.providers.card.phoneMissing}
                </span>
              </div>
              <div>
                <span className="text-slate-400 block">
                  {t.providers.card.hoursLabel}
                </span>
                <span className="font-medium text-slate-800">
                  {activeProvider.opening_hours ||
                    t.providers.card.hoursMissing}
                </span>
              </div>
              {activeProvider.osm_url && (
                <div className="col-span-2 pt-1">
                  <a
                    href={activeProvider.osm_url}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-teal-700 hover:underline font-medium"
                  >
                    <ExternalLink className="w-3.5 h-3.5" />
                    <span>OpenStreetMap Source</span>
                  </a>
                </div>
              )}
            </div>

            {/* Simulated Slot Selection & Form */}
            <form onSubmit={handleSubmitSimulatedRequest} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  {t.providers.modal.selectDate}
                </label>
                <input
                  type="date"
                  required
                  value={selectedDate}
                  onChange={(e) => handleDateChange(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1.5">
                  {t.providers.modal.selectSlot}
                </label>
                {slotsLoading ? (
                  <div className="py-4 flex justify-center">
                    <Loader2 className="w-5 h-5 animate-spin text-teal-600" />
                  </div>
                ) : (
                  <div className="grid grid-cols-3 sm:grid-cols-4 gap-2">
                    {slots.map((slot) => {
                      const active =
                        selectedTime === slot.time && slot.available;
                      return (
                        <button
                          key={slot.time}
                          type="button"
                          disabled={!slot.available}
                          onClick={() => setSelectedTime(slot.time)}
                          className={`px-2.5 py-2 rounded-xl text-xs font-semibold border transition-colors ${
                            !slot.available
                              ? "bg-slate-100 text-slate-400 border-slate-200 cursor-not-allowed line-through"
                              : active
                                ? "bg-teal-600 text-white border-teal-600"
                                : "bg-white hover:bg-teal-50 text-slate-800 border-slate-200 cursor-pointer"
                          }`}
                        >
                          <span dir="ltr">{slot.time}</span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>

              <div className="grid sm:grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    {t.providers.modal.patientName} *
                  </label>
                  <input
                    type="text"
                    required
                    minLength={2}
                    value={patientName}
                    onChange={(e) => setPatientName(e.target.value)}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm"
                  />
                </div>
                <div>
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    {t.providers.modal.patientPhone} *
                  </label>
                  <input
                    type="tel"
                    required
                    minLength={6}
                    value={patientPhone}
                    onChange={(e) => setPatientPhone(e.target.value)}
                    className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm"
                  />
                </div>
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  {t.providers.modal.notes}
                </label>
                <input
                  type="text"
                  value={requestNotes}
                  onChange={(e) => setRequestNotes(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 text-sm"
                />
              </div>

              {modalError && (
                <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs">
                  {modalError}
                </div>
              )}

              {modalSuccess && (
                <div className="p-3.5 rounded-xl bg-amber-50 border border-amber-300 text-amber-950 text-xs space-y-1">
                  <p className="font-bold">{t.providers.modal.successBanner}</p>
                  <p className="font-mono text-[11px] text-slate-600">
                    ID: {modalSuccess.id}
                  </p>
                </div>
              )}

              <button
                type="submit"
                disabled={submitting || !selectedTime}
                className="w-full inline-flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-teal-600 hover:bg-teal-700 disabled:bg-slate-200 disabled:text-slate-400 text-white font-semibold text-sm transition-colors cursor-pointer"
              >
                <span>
                  {submitting
                    ? t.providers.modal.submitting
                    : t.providers.modal.submitRequest}
                </span>
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

interface PersonalReminder {
  id: string;
  providerName: string;
  date: string;
  time: string;
  address: string;
  notes: string;
  status: "planned" | "attended" | "cancelled";
}

const RemindersAndRequestsScreen = ({
  t,
  simulatedRequests,
  onCancelSimulatedRequest,
  reminders,
  onSaveReminder,
  onDeleteReminder,
  prefillProvider,
  clearPrefill,
}: {
  t: any;
  simulatedRequests: SimulatedAppointmentRequest[];
  onCancelSimulatedRequest: (id: string) => Promise<void>;
  reminders: PersonalReminder[];
  onSaveReminder: (rem: PersonalReminder) => void;
  onDeleteReminder: (id: string) => void;
  prefillProvider: { providerName: string; address: string } | null;
  clearPrefill: () => void;
}) => {
  const [showForm, setShowForm] = useState(Boolean(prefillProvider));
  const [editingId, setEditingId] = useState<string | null>(null);
  const [selectedRequestDetail, setSelectedRequestDetail] =
    useState<SimulatedAppointmentRequest | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const [providerName, setProviderName] = useState("");
  const [date, setDate] = useState("");
  const [time, setTime] = useState("");
  const [address, setAddress] = useState("");
  const [notes, setNotes] = useState("");
  const [status, setStatus] = useState<"planned" | "attended" | "cancelled">(
    "planned",
  );

  useEffect(() => {
    if (prefillProvider) {
      setEditingId(null);
      setProviderName(prefillProvider.providerName || "");
      setAddress(prefillProvider.address || "");
      setDate("2026-12-20");
      setTime("09:30");
      setNotes("");
      setStatus("planned");
      setShowForm(true);
      clearPrefill();
    }
  }, [prefillProvider, clearPrefill]);

  const handleInspectRequest = async (id: string) => {
    setActionError(null);
    try {
      const detail = await fetchAppointmentRequestDetail(id);
      setSelectedRequestDetail(detail);
    } catch (err: any) {
      setActionError(err.message || "Access denied");
    }
  };

  const openNewForm = () => {
    setEditingId(null);
    setProviderName("");
    setDate("");
    setTime("");
    setAddress("");
    setNotes("");
    setStatus("planned");
    setShowForm(true);
  };

  const openEditForm = (rem: PersonalReminder) => {
    setEditingId(rem.id);
    setProviderName(rem.providerName);
    setDate(rem.date);
    setTime(rem.time);
    setAddress(rem.address);
    setNotes(rem.notes);
    setStatus(rem.status);
    setShowForm(true);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!providerName.trim() || !date) return;

    onSaveReminder({
      id: editingId || `rem-${Date.now()}`,
      providerName: providerName.trim(),
      date,
      time: time || "09:00",
      address: address.trim(),
      notes: notes.trim(),
      status,
    });
    setShowForm(false);
    setEditingId(null);
  };

  const statusStyles = {
    planned: "bg-teal-50 text-teal-800 border-teal-200",
    attended: "bg-emerald-50 text-emerald-800 border-emerald-200",
    cancelled: "bg-slate-100 text-slate-600 border-slate-200",
  };

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 py-6 sm:py-10 space-y-8">
      <div className="space-y-1">
        <h1 className="text-2xl sm:text-3xl font-bold text-slate-900">
          {t.reminders.title}
        </h1>
        <p className="text-xs sm:text-sm text-slate-600 max-w-2xl">
          {t.reminders.subtitle}
        </p>
      </div>

      {actionError && (
        <div className="p-3.5 rounded-2xl bg-rose-50 border border-rose-200 text-rose-800 text-xs">
          {actionError}
        </div>
      )}

      {/* SECTION A: Session-Scoped Simulated Appointment Requests */}
      <section className="space-y-3.5">
        <h2 className="text-lg font-bold text-slate-900">
          {t.reminders.simulatedSectionTitle}
        </h2>

        {simulatedRequests.length === 0 ? (
          <div className="bg-white rounded-2xl p-6 border border-slate-200/80 text-sm text-slate-500">
            {t.reminders.simulatedEmpty}
          </div>
        ) : (
          <div className="space-y-3">
            {simulatedRequests.map((req) => (
              <div
                key={req.id}
                className="bg-white rounded-2xl p-5 border border-slate-200/90 shadow-2xs flex flex-col sm:flex-row sm:items-center justify-between gap-4"
              >
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
                        req.status === "simulated_pending"
                          ? "bg-amber-50 text-amber-900 border-amber-300"
                          : "bg-slate-100 text-slate-600 border-slate-200"
                      }`}
                    >
                      {req.status === "simulated_pending"
                        ? t.reminders.simulatedBadge
                        : t.reminders.cancelledBadge}
                    </span>
                  </div>

                  <h3 className="font-bold text-slate-900 text-base">
                    {req.provider_name || `Provider #${req.provider_id}`}
                  </h3>

                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs sm:text-sm text-slate-600">
                    <span className="inline-flex items-center gap-1.5 font-medium text-slate-800">
                      <Calendar className="w-4 h-4 text-teal-600" />
                      {req.requested_date}
                    </span>
                    <span className="inline-flex items-center gap-1.5 font-medium text-slate-800">
                      <Clock className="w-4 h-4 text-teal-600" />
                      {req.requested_time}
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <User className="w-4 h-4 text-slate-400" />
                      {req.patient_name} ({req.patient_phone})
                    </span>
                  </div>

                  <p className="text-[11px] text-amber-800">
                    {req.status_notice}
                  </p>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => handleInspectRequest(req.id)}
                    className="px-3.5 py-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-semibold"
                  >
                    {t.reminders.viewDetailsBtn}
                  </button>
                  {req.status === "simulated_pending" && (
                    <button
                      type="button"
                      onClick={() => onCancelSimulatedRequest(req.id)}
                      className="px-3.5 py-2 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-700 text-xs font-semibold"
                    >
                      {t.reminders.cancelRequestBtn}
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {selectedRequestDetail && (
        <div className="p-4 rounded-2xl bg-slate-900 text-white text-xs space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="font-bold text-amber-400">
              {selectedRequestDetail.status.toUpperCase()} —{" "}
              {selectedRequestDetail.id}
            </span>
            <button onClick={() => setSelectedRequestDetail(null)}>
              <X className="w-4 h-4" />
            </button>
          </div>
          <p>{selectedRequestDetail.status_notice}</p>
          {selectedRequestDetail.notes && (
            <p>Notes: {selectedRequestDetail.notes}</p>
          )}
        </div>
      )}

      {/* SECTION B: Manual Personal Reminders */}
      <section className="space-y-4 pt-2 border-t border-slate-200">
        <div className="flex items-center justify-between gap-4">
          <h2 className="text-lg font-bold text-slate-900">
            {t.reminders.personalSectionTitle}
          </h2>
          <button
            type="button"
            onClick={openNewForm}
            className="inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-2xl bg-teal-600 hover:bg-teal-700 text-white font-semibold text-xs sm:text-sm shadow-xs transition-colors"
          >
            <Plus className="w-4 h-4" />
            <span>{t.reminders.addBtn}</span>
          </button>
        </div>

        {showForm && (
          <form
            onSubmit={handleSubmit}
            className="bg-white rounded-3xl p-6 border border-teal-200 shadow-sm space-y-4"
          >
            <div className="flex items-center justify-between border-b border-slate-100 pb-3">
              <h3 className="font-bold text-slate-900 text-base sm:text-lg">
                {editingId ? t.reminders.editTitle : t.reminders.formTitle}
              </h3>
              <button
                type="button"
                onClick={() => setShowForm(false)}
                className="text-slate-400 hover:text-slate-700"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="grid sm:grid-cols-2 gap-4">
              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  {t.reminders.fields.provider} *
                </label>
                <input
                  type="text"
                  required
                  value={providerName}
                  onChange={(e) => setProviderName(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-teal-500 outline-none text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  {t.reminders.fields.date} *
                </label>
                <input
                  type="date"
                  required
                  value={date}
                  onChange={(e) => setDate(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-teal-500 outline-none text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  {t.reminders.fields.time}
                </label>
                <input
                  type="time"
                  value={time}
                  onChange={(e) => setTime(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-teal-500 outline-none text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  {t.reminders.fields.address}
                </label>
                <input
                  type="text"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-teal-500 outline-none text-sm"
                />
              </div>

              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  {t.reminders.fields.status}
                </label>
                <select
                  value={status}
                  onChange={(e) => setStatus(e.target.value as any)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-teal-500 outline-none text-sm"
                >
                  <option value="planned">
                    {t.reminders.statuses.planned}
                  </option>
                  <option value="attended">
                    {t.reminders.statuses.attended}
                  </option>
                  <option value="cancelled">
                    {t.reminders.statuses.cancelled}
                  </option>
                </select>
              </div>

              <div className="sm:col-span-2">
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  {t.reminders.fields.notes}
                </label>
                <textarea
                  rows={2}
                  value={notes}
                  onChange={(e) => setNotes(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl bg-slate-50 border border-slate-200 focus:bg-white focus:border-teal-500 outline-none text-sm"
                />
              </div>
            </div>

            <div className="flex items-center justify-end gap-2.5 pt-2">
              <button
                type="button"
                onClick={() => setShowForm(false)}
                className="px-4 py-2.5 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 text-xs sm:text-sm font-medium"
              >
                {t.reminders.cancelBtn}
              </button>
              <button
                type="submit"
                className="px-5 py-2.5 rounded-xl bg-teal-600 hover:bg-teal-700 text-white text-xs sm:text-sm font-semibold"
              >
                {t.reminders.saveBtn}
              </button>
            </div>
          </form>
        )}

        {reminders.length === 0 ? (
          <div className="bg-white rounded-3xl p-8 border border-slate-200/80 text-center space-y-2">
            <Bell className="w-8 h-8 text-slate-300 mx-auto" />
            <p className="text-sm text-slate-500">{t.reminders.empty}</p>
          </div>
        ) : (
          <div className="space-y-3.5">
            {reminders.map((rem) => (
              <div
                key={rem.id}
                className="bg-white rounded-2xl p-5 border border-slate-200/90 shadow-2xs flex flex-col sm:flex-row sm:items-center justify-between gap-4"
              >
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`px-2.5 py-0.5 rounded-full text-xs font-semibold border ${
                        statusStyles[rem.status] || statusStyles.planned
                      }`}
                    >
                      {t.reminders.statuses[rem.status]}
                    </span>
                    <span className="px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-700 text-[11px] font-medium">
                      {t.reminders.personalBadge}
                    </span>
                  </div>

                  <h3 className="font-bold text-slate-900 text-base">
                    {rem.providerName}
                  </h3>

                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs sm:text-sm text-slate-600">
                    <span className="inline-flex items-center gap-1.5 font-medium text-slate-800">
                      <Calendar className="w-4 h-4 text-teal-600" />
                      {rem.date}
                    </span>
                    {rem.time && (
                      <span className="inline-flex items-center gap-1.5 font-medium text-slate-800">
                        <Clock className="w-4 h-4 text-teal-600" />
                        {rem.time}
                      </span>
                    )}
                    {rem.address && (
                      <span className="inline-flex items-center gap-1.5">
                        <MapPin className="w-4 h-4 text-slate-400" />
                        {rem.address}
                      </span>
                    )}
                  </div>

                  {rem.notes && (
                    <p className="text-xs text-slate-500 bg-slate-50 px-3 py-2 rounded-xl border border-slate-100">
                      {rem.notes}
                    </p>
                  )}
                </div>

                <div className="flex items-center gap-2 self-end sm:self-center shrink-0">
                  <button
                    type="button"
                    onClick={() => openEditForm(rem)}
                    className="p-2 rounded-xl bg-slate-100 hover:bg-slate-200 text-slate-700 transition-colors"
                    title="Edit"
                  >
                    <Edit3 className="w-4 h-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => onDeleteReminder(rem.id)}
                    className="p-2 rounded-xl bg-rose-50 hover:bg-rose-100 text-rose-600 transition-colors"
                    title="Delete"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
};

export default function App() {
  const [lang, setLang] = useState<LangCode>("ar");
  const [activeScreen, setActiveScreen] = useState("home");
  const [messages, setMessages] = useState<
    Array<{ id: string; sender: "user" | "bot"; text: string }>
  >([]);
  const [questionStep, setQuestionStep] = useState(1);
  const [triageTurn, setTriageTurn] = useState<TriageTurnResponse | null>(null);
  const [triageAnswers, setTriageAnswers] = useState<TriageAnswer[]>([]);
  const [triageSymptoms, setTriageSymptoms] = useState<string[]>([]);
  const [isTriageLoading, setIsTriageLoading] = useState(false);
  const [reminders, setReminders] = useState<PersonalReminder[]>([]);
  const [simulatedRequests, setSimulatedRequests] = useState<
    SimulatedAppointmentRequest[]
  >([]);
  const [prefillProvider, setPrefillProvider] = useState<{
    providerName: string;
    address: string;
  } | null>(null);

  const t = TRANSLATIONS[lang] || TRANSLATIONS.ar;

  const refreshSimulatedRequests = useCallback(async () => {
    try {
      await ensurePatientSession();
      const items = await fetchSessionAppointmentRequests();
      setSimulatedRequests(items);
    } catch {
      // Backend offline fallback
    }
  }, []);

  useEffect(() => {
    refreshSimulatedRequests();
  }, [refreshSimulatedRequests]);

  const handleStartConversation = async (
    firstMessageText?: string,
    identifiedSymptoms: string[] = [],
  ) => {
    if (!firstMessageText) {
      setMessages([]);
      setQuestionStep(1);
      setTriageTurn(null);
      setTriageAnswers([]);
      setTriageSymptoms([]);
      setIsTriageLoading(false);
      setActiveScreen("home");
      return;
    }

    const detectedLang = detectLanguageFromText(firstMessageText, lang);
    setLang(detectedLang);
    const targetT = TRANSLATIONS[detectedLang];
    const initialSymptoms = identifiedSymptoms;
    setTriageSymptoms(initialSymptoms);
    setTriageAnswers([]);
    setTriageTurn(null);
    setMessages([{ id: `u-${Date.now()}`, sender: "user", text: firstMessageText }]);
    setQuestionStep(1);
    setActiveScreen("chat");
    setIsTriageLoading(true);
    try {
      const response = await requestTriageTurn({
        symptoms: initialSymptoms,
        answers: [],
        language: detectedLang,
      });
      setTriageTurn(response);
      if (response.outcome === "Emergency") {
        setActiveScreen("result");
      }
      setMessages((prev) => [
        ...prev,
        {
          id: `b-${Date.now()}`,
          sender: "bot",
          text:
            response.status === "question"
              ? response.question || targetT.chat.needsReview
              : response.status === "complete"
                ? targetT.chat.followUps.done
                : targetT.chat.needsReview,
        },
      ]);
    } catch (error) {
      console.error("Unable to start triage conversation:", error);
      setMessages((prev) => [
        ...prev,
        { id: `b-${Date.now()}`, sender: "bot", text: targetT.chat.serviceError },
      ]);
    } finally {
      setIsTriageLoading(false);
    }
  };

  const handleSendChatReply = async (
    replyText: string,
    value: "yes" | "no",
  ) => {
    if (!triageTurn?.symptom || isTriageLoading) return;
    const answer: TriageAnswer = {
      symptom: triageTurn.symptom,
      value,
      language: lang,
      text: replyText,
    };
    const nextAnswers = [...triageAnswers, answer];
    setIsTriageLoading(true);
    try {
      const response = await requestTriageTurn({
        symptoms: triageSymptoms,
        answers: nextAnswers,
        language: lang,
      });
      setTriageAnswers(nextAnswers);
      setTriageTurn(response);
      if (response.outcome === "Emergency") {
        setActiveScreen("result");
      }
      setQuestionStep((step) => step + 1);
      setMessages((prev) => [
        ...prev,
        { id: `u-${Date.now()}`, sender: "user", text: replyText },
        {
          id: `b-${Date.now() + 1}`,
          sender: "bot",
          text:
            response.status === "question"
              ? response.question || t.chat.needsReview
              : response.status === "complete"
                ? t.chat.followUps.done
                : t.chat.needsReview,
        },
      ]);
    } catch (error) {
      console.error("Unable to submit triage answer:", error);
      setMessages((prev) => [
        ...prev,
        { id: `u-${Date.now()}`, sender: "user", text: replyText },
        { id: `b-${Date.now() + 1}`, sender: "bot", text: t.chat.serviceError },
      ]);
    } finally {
      setIsTriageLoading(false);
    }
  };

  const userSymptomMessages = useMemo(() => {
    const userMsgs = messages
      .filter((m) => m.sender === "user")
      .map((m) => m.text);
    return userMsgs.length > 0 ? userMsgs : [QUICK_EXAMPLES[lang][0]];
  }, [messages]);

  const triageOrientation = useMemo(() => {
    if (triageTurn?.status !== "complete") return "needs_review";
    if (triageTurn?.outcome === "Emergency") return "emergency";
    if (triageTurn?.outcome === "Consultation") return "consultation";
    if (triageTurn?.outcome === "Self-Care") return "non_urgent";
    return "needs_review";
  }, [triageTurn]);

  const handleSaveReminder = (reminderObj: PersonalReminder) => {
    setReminders((prev) => {
      const exists = prev.some((r) => r.id === reminderObj.id);
      if (exists) {
        return prev.map((r) => (r.id === reminderObj.id ? reminderObj : r));
      }
      return [reminderObj, ...prev];
    });
  };

  const handleDeleteReminder = (id: string) => {
    setReminders((prev) => prev.filter((r) => r.id !== id));
  };

  const handleLogReminderFromProvider = (provider: BackendProvider) => {
    setPrefillProvider({
      providerName: getProviderDisplayName(provider, t.providers.card.unnamed),
      address: [provider.address, provider.commune, provider.wilaya]
        .filter(Boolean)
        .join(", "),
    });
    setActiveScreen("reminders");
  };

  const handleCancelSimulatedRequest = async (id: string) => {
    await cancelSessionAppointmentRequest(id);
    await refreshSimulatedRequests();
  };

  const activeBadgeCount =
    reminders.filter((r) => r.status === "planned").length +
    simulatedRequests.filter((r) => r.status === "simulated_pending").length;

  return (
    <div
      dir={t.dir}
      className="min-h-screen bg-slate-50 text-slate-900 flex flex-col selection:bg-teal-100 selection:text-teal-900"
    >
      <style>{`
        @import url('https://fonts.googleapis.com/css2?family=Cairo:wght@400;500;600;700;800&family=Inter:wght@400;500;600;700&display=swap');
        body {
          font-family: ${
            t.dir === "rtl"
              ? "'Cairo', 'Inter', sans-serif"
              : "'Inter', 'Cairo', sans-serif"
          };
        }
      `}</style>

      <TopNavigation
        t={t}
        lang={lang}
        setLang={setLang}
        activeScreen={activeScreen}
        setActiveScreen={setActiveScreen}
        badgeCount={activeBadgeCount}
      />

      <main className="flex-1">
        {activeScreen === "home" && (
          <HomeScreen t={t} lang={lang} onStartConversation={handleStartConversation} />
        )}

        {activeScreen === "chat" && (
          <ChatbotScreen
            t={t}
            lang={lang}
            messages={messages}
            questionStep={questionStep}
            turnStatus={triageTurn?.status ?? null}
            isLoading={isTriageLoading}
            onSendMessage={handleSendChatReply}
            onStartNewChat={handleStartConversation}
            onViewResult={() => setActiveScreen("result")}
          />
        )}

        {activeScreen === "result" && (
          <TriageResultScreen
            t={t}
            orientation={triageOrientation}
            userMessages={userSymptomMessages}
            selfCareGuidance={
              triageTurn?.status === "complete" &&
              triageTurn.outcome === "Self-Care"
                ? (triageTurn.self_care_guidance ?? [])
                : []
            }
            onContinueAssessment={() => setActiveScreen("chat")}
            onDiscoverProviders={() => setActiveScreen("providers")}
            onStartNewAssessment={() => handleStartConversation("")}
          />
        )}

        {activeScreen === "providers" && (
          <ProviderDiscoveryScreen
            t={t}
            onLogReminderFromProvider={handleLogReminderFromProvider}
            onSimulatedRequestCreated={refreshSimulatedRequests}
          />
        )}

        {activeScreen === "reminders" && (
          <RemindersAndRequestsScreen
            t={t}
            simulatedRequests={simulatedRequests}
            onCancelSimulatedRequest={handleCancelSimulatedRequest}
            reminders={reminders}
            onSaveReminder={handleSaveReminder}
            onDeleteReminder={handleDeleteReminder}
            prefillProvider={prefillProvider}
            clearPrefill={() => setPrefillProvider(null)}
          />
        )}
      </main>
    </div>
  );
}
