class Timed:
    """A bulletproof timing decorator that works on functions and class methods.
        How to use it
        # 1. On a regular function:
    @Timed
    def bubble_sort(arr):
        arr.sort()
        return arr

    result = bubble_sort([5, 2, 8, 1])
    print("Result:", result)
    print("Elapsed:", bubble_sort.elapsed)  #  Works cleanly! No errors!


    # 2. On a class method:
    class TradeProcessor:
        @Timed
        def execute(self, symbol):
            # do trade logic
            return f"Bought {symbol}"

    bot = TradeProcessor()
    res = bot.execute("NVDA")
    print(res)
    print("Execution time:", bot.execute.elapsed)  #  Works on methods too!
    """

    def __init__(self, func):
        """Wrap a callable so its run time is recorded.

        Args:
            func (Callable): The function or method to time.
        """
        self.func = func
        self.elapsed = 0.0
        wraps(func)(self)

    def __call__(self, *args, **kwargs):
        """Call the wrapped function and store its elapsed time.

        Args:
            *args: Positional arguments passed to the wrapped function.
            **kwargs: Keyword arguments passed to the wrapped function.

        Returns:
            object: Whatever the wrapped function returns.
        """
        start = time.perf_counter()
        result = self.func(*args, **kwargs)
        self.elapsed = time.perf_counter() - start
        return result

    # This allows it to work seamlessly on class methods too!
    def __get__(self, instance, cls):
        """Bind the timer to an instance when accessed as a method.

        Args:
            instance (object | None): The instance the attribute was accessed
                on, or None for access through the class.
            cls (type): The class the attribute was accessed on.

        Returns:
            Timed | types.MethodType: This object for class access, or a
            bound method for instance access.
        """
        if instance is None:
            return self
        return types.MethodType(self, instance)
        