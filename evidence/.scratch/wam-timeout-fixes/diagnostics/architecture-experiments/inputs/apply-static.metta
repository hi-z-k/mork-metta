(= (map-flat $f ()) ())
(= (map-flat $f (cons $x $xs)) (cons (+ 1 $x) (map-flat $f $xs)))

(= (range $n)
   (if (== $n 0) ()
       (cons $n (range (- $n 1)))))



(= (fold-nested $f $init ()) $init)
(= (fold-nested $f $init (cons $x $xs))
      (if (is-expr $x)
        (fold-nested $f (fold-nested $f $init $x) $xs)
        (fold-nested $f (+ $init $x) $xs)))

(= (deep-nest $n)
   (if (== $n 0) ()
       (cons (range 50) (deep-nest (- $n 1)))))



(= (apply-many $f $n $x)
   (if (== $n 0) $x
       (apply-many $f (- $n 1) (+ 1 $x))))

!(test (apply-many (+ 1) 100000 0) 100000)

(= (poly $f $n)
   (if (== $n 0) 0
       (+ (+ 1 $n) (poly $f (- $n 1)))))

