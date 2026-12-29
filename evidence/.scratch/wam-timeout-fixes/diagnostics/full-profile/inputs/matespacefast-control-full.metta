(= (rewriteK $t $n)
   (if (== $n 0)
       done
       (let* (($_1 (quote ()))
              ($_2 (quote ()))
              ($_3 (quote ())))
             ((rewriteK (M $t) (- $n 1))
              (rewriteK (W $t) (- $n 1))))))

;Apply the rewrites K times, then match:
(= (mate-space-demo $K)
   (let* (($s (add-atom &self (num Z)))
          ($g (rewriteK Z $K)))
          done))

!(mate-space-demo 19)
!(test (length (collapse (match &self (num Z) (num Z)))) 1)
!(test (length (collapse (match &self (num (M Z)) (num (M Z))))) 0)
