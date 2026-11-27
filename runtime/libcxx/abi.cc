// C++ ABI support for lms-elf-g++ (no exceptions, no RTTI): operator
// new/delete, pure virtual calls, thread safe static initialisation
// guards and destructor registration for global objects.
#include <new>
#include <cstdlib>
#include <cstdio>
#include <ev3/task.h>

// ---- operator new / delete ---------------------------------------------

namespace
{
  void *
  checked_malloc (std::size_t n)
  {
    void *p = std::malloc (n ? n : 1);
    if (!p)
      {
	std::fputs ("operator new: out of memory\n", stderr);
	std::abort ();
      }
    return p;
  }

  // Over-aligned allocations keep the malloc pointer just below the block.
  void *
  aligned_malloc (std::size_t n, std::size_t align, bool fail_hard)
  {
    if (align < sizeof (void *))
      align = sizeof (void *);
    char *raw = static_cast<char *> (std::malloc (n + align + sizeof (void *)));
    if (!raw)
      {
	if (fail_hard)
	  {
	    std::fputs ("operator new: out of memory\n", stderr);
	    std::abort ();
	  }
	return nullptr;
      }
    std::size_t addr = reinterpret_cast<std::size_t> (raw + sizeof (void *));
    addr = (addr + align - 1) & ~(align - 1);
    reinterpret_cast<void **> (addr)[-1] = raw;
    return reinterpret_cast<void *> (addr);
  }

  void
  aligned_free (void *p)
  {
    if (p)
      std::free (static_cast<void **> (p)[-1]);
  }
}

const std::nothrow_t std::nothrow{};

void *operator new (std::size_t n) { return checked_malloc (n); }
void *operator new[] (std::size_t n) { return checked_malloc (n); }
void *operator new (std::size_t n, const std::nothrow_t &) noexcept { return std::malloc (n ? n : 1); }
void *operator new[] (std::size_t n, const std::nothrow_t &) noexcept { return std::malloc (n ? n : 1); }
void operator delete (void *p) noexcept { std::free (p); }
void operator delete[] (void *p) noexcept { std::free (p); }
void operator delete (void *p, std::size_t) noexcept { std::free (p); }
void operator delete[] (void *p, std::size_t) noexcept { std::free (p); }
void operator delete (void *p, const std::nothrow_t &) noexcept { std::free (p); }
void operator delete[] (void *p, const std::nothrow_t &) noexcept { std::free (p); }

void *operator new (std::size_t n, std::align_val_t a)
{ return aligned_malloc (n, static_cast<std::size_t> (a), true); }
void *operator new[] (std::size_t n, std::align_val_t a)
{ return aligned_malloc (n, static_cast<std::size_t> (a), true); }
void *operator new (std::size_t n, std::align_val_t a, const std::nothrow_t &) noexcept
{ return aligned_malloc (n, static_cast<std::size_t> (a), false); }
void *operator new[] (std::size_t n, std::align_val_t a, const std::nothrow_t &) noexcept
{ return aligned_malloc (n, static_cast<std::size_t> (a), false); }
void operator delete (void *p, std::align_val_t) noexcept { aligned_free (p); }
void operator delete[] (void *p, std::align_val_t) noexcept { aligned_free (p); }
void operator delete (void *p, std::size_t, std::align_val_t) noexcept { aligned_free (p); }
void operator delete[] (void *p, std::size_t, std::align_val_t) noexcept { aligned_free (p); }

// ---- ABI entry points ----------------------------------------------------

namespace
{
  mutex_t guard_lock = MUTEX_INITIALIZER;

  struct atexit_entry
  {
    void (*fn) (void *);
    void *arg;
  };
  const int max_atexit = 64;
  atexit_entry atexit_table[max_atexit];
  int atexit_count;
}

extern "C"
{
  void *__dso_handle = &__dso_handle;

  void
  __cxa_pure_virtual ()
  {
    std::fputs ("pure virtual function called\n", stderr);
    std::abort ();
  }

  void
  __cxa_deleted_virtual ()
  {
    std::fputs ("deleted virtual function called\n", stderr);
    std::abort ();
  }

  // Guard object (generic C++ ABI, 64 bit): byte 0 = initialised,
  // byte 1 = initialisation in progress.
  int
  __cxa_guard_acquire (long long *g)
  {
    volatile char *b = reinterpret_cast<volatile char *> (g);
    if (b[0])
      return 0;
    mutex_lock (&guard_lock);
    while (b[1])
      {
	// another task is running the initialiser
	mutex_unlock (&guard_lock);
	task_yield ();
	mutex_lock (&guard_lock);
      }
    if (b[0])
      {
	mutex_unlock (&guard_lock);
	return 0;
      }
    b[1] = 1;
    mutex_unlock (&guard_lock);
    return 1;
  }

  void
  __cxa_guard_release (long long *g)
  {
    volatile char *b = reinterpret_cast<volatile char *> (g);
    b[0] = 1;
    b[1] = 0;
  }

  void
  __cxa_guard_abort (long long *g)
  {
    reinterpret_cast<volatile char *> (g)[1] = 0;
  }

  int
  __cxa_atexit (void (*fn) (void *), void *arg, void *dso)
  {
    (void) dso;
    mutex_lock (&guard_lock);
    int ok = atexit_count < max_atexit;
    if (ok)
      atexit_table[atexit_count++] = { fn, arg };
    mutex_unlock (&guard_lock);
    return ok ? 0 : -1;
  }

  void
  __cxa_finalize (void *dso)
  {
    (void) dso;
    while (atexit_count > 0)
      {
	atexit_entry e = atexit_table[--atexit_count];
	e.fn (e.arg);
      }
  }
}

// Run the destructors of global objects when the program ends: before the
// C library flushes stdout (that destructor has priority 101).
__attribute__ ((destructor)) static void
run_global_destructors ()
{
  __cxa_finalize (nullptr);
}

namespace std
{
  [[noreturn]] void
  terminate () noexcept
  {
    std::fputs ("terminate called\n", stderr);
    std::abort ();
  }
}
