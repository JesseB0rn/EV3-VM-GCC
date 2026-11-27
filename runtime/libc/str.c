#include <string.h>
#include <stdlib.h>

size_t
strlen (const char *s)
{
  const char *p = s;
  while (*p)
    p++;
  return p - s;
}

size_t
strnlen (const char *s, size_t max)
{
  size_t n = 0;
  while (n < max && s[n])
    n++;
  return n;
}

char *
strcpy (char *d, const char *s)
{
  memcpy (d, s, strlen (s) + 1);
  return d;
}

char *
strncpy (char *d, const char *s, size_t n)
{
  size_t l = strnlen (s, n);
  memcpy (d, s, l);
  if (l < n)
    memset (d + l, 0, n - l);
  return d;
}

char *
strcat (char *d, const char *s)
{
  strcpy (d + strlen (d), s);
  return d;
}

char *
strncat (char *d, const char *s, size_t n)
{
  char *e = d + strlen (d);
  size_t l = strnlen (s, n);
  memcpy (e, s, l);
  e[l] = 0;
  return d;
}

int
strcmp (const char *a, const char *b)
{
  const unsigned char *p = (const unsigned char *) a, *q = (const unsigned char *) b;
  while (*p && *p == *q)
    p++, q++;
  return *p - *q;
}

int
strncmp (const char *a, const char *b, size_t n)
{
  const unsigned char *p = (const unsigned char *) a, *q = (const unsigned char *) b;
  for (; n; n--, p++, q++)
    {
      if (*p != *q)
	return *p - *q;
      if (!*p)
	break;
    }
  return 0;
}

char *
strchr (const char *s, int c)
{
  for (;; s++)
    {
      if (*s == (char) c)
	return (char *) s;
      if (!*s)
	return 0;
    }
}

char *
strrchr (const char *s, int c)
{
  const char *r = 0;
  for (;; s++)
    {
      if (*s == (char) c)
	r = s;
      if (!*s)
	return (char *) r;
    }
}

char *
strstr (const char *h, const char *n)
{
  size_t l = strlen (n);
  if (!l)
    return (char *) h;
  for (; *h; h++)
    if (*h == *n && !strncmp (h, n, l))
      return (char *) h;
  return 0;
}

size_t
strspn (const char *s, const char *accept)
{
  size_t n = 0;
  while (s[n] && strchr (accept, s[n]))
    n++;
  return n;
}

size_t
strcspn (const char *s, const char *reject)
{
  size_t n = 0;
  while (s[n] && !strchr (reject, s[n]))
    n++;
  return n;
}

char *
strpbrk (const char *s, const char *accept)
{
  s += strcspn (s, accept);
  return *s ? (char *) s : 0;
}

char *
strtok (char *s, const char *delim)
{
  static char *save;
  if (!s)
    s = save;
  if (!s)
    return 0;
  s += strspn (s, delim);
  if (!*s)
    {
      save = 0;
      return 0;
    }
  char *e = s + strcspn (s, delim);
  if (*e)
    {
      *e = 0;
      save = e + 1;
    }
  else
    save = 0;
  return s;
}

char *
strdup (const char *s)
{
  size_t l = strlen (s) + 1;
  char *d = malloc (l);
  if (d)
    memcpy (d, s, l);
  return d;
}

char *
strerror (int e)
{
  switch (e)
    {
    case 0: return "Success";
    case 12: return "Out of memory";
    case 22: return "Invalid argument";
    case 33: return "Domain error";
    case 34: return "Result out of range";
    default: return "Unknown error";
    }
}
