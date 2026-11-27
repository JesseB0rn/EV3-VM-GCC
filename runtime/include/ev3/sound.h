/* ev3/sound.h - the speaker.  */
#ifndef _EV3_SOUND_H
#define _EV3_SOUND_H

#include <lms.h>

#ifdef __cplusplus
extern "C" {
#endif
/* Play a tone: VOLUME 0..100, FREQ Hz, DURATION ms.  */
LMS_INLINE void
sound_tone (int volume, int freq, int ms)
{
  __asm__ volatile ("SOUND TONE, %0, %1, %2" :: "r" (volume), "r" (freq), "r" (ms));
}

/* Play a sound file (path without the .rsf extension), e.g.
   "../prjs/SD_Card/sounds/hello" or "./ui/DownloadSucces".  */
LMS_INLINE void
sound_play (int volume, const char *name)
{
  __asm__ volatile (LMS_STRING_TO_SCRATCH ("%1")
		    "SOUND PLAY, %0, $scr" :: "r" (volume), "r" (name) : "memory");
}

LMS_INLINE void
sound_repeat (int volume, const char *name)
{
  __asm__ volatile (LMS_STRING_TO_SCRATCH ("%1")
		    "SOUND REPEAT, %0, $scr" :: "r" (volume), "r" (name) : "memory");
}

LMS_INLINE void
sound_stop (void)
{
  __asm__ volatile ("SOUND BREAK");
}

LMS_INLINE int
sound_busy (void)
{
  int b = 0;
  __asm__ volatile ("SOUND_TEST %0" : "+r" (b));
  return (unsigned char) b;
}

/* Block until the current sound has finished.  */
LMS_INLINE void
sound_wait (void)
{
  __asm__ volatile ("SOUND_READY" ::: "memory");
}

#ifdef __cplusplus
}
#endif

#endif /* _EV3_SOUND_H */
